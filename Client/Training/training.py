import json
import os
import time
import traceback
from flask import Flask, request, make_response
from sfl_framework import Model_Wrapper
from sfl_framework.valkey_client import read, write, append_record, incr, client_key
from sfl_framework.events import send_event

try:
    from cloudevents.http import from_http
except ImportError:
    from cloudevents.v1.http import from_http

app = Flask(__name__)

MODEL_NAME     = os.environ.get("MODEL_NAME",     "linear_regression")
NUM_LOCAL_AGGS = int(os.environ.get("NUM_LOCAL_AGGS", "1"))
METRICS_LIMIT  = int(os.environ.get("METRICS_LIMIT",  "200"))

node_cache: dict = {}


def get_model(client_id: str) -> Model_Wrapper:
    key = f"{client_id}:{MODEL_NAME}"
    if key not in node_cache:
        node_cache[key] = Model_Wrapper(model_name=MODEL_NAME, node_id=client_id)
    return node_cache[key]


def _local_id_for(client_id: str) -> str:
    try:
        n = int(client_id.split("-")[-1])
    except (ValueError, IndexError):
        n = abs(hash(client_id))
    return f"local-agg-{(n - 1) % NUM_LOCAL_AGGS + 1}"


@app.route("/", methods=["POST"])
def train():
    try:
        event = from_http(request.headers, request.get_data())
        if event["type"] != "data.preprocessed":
            return "Ignored", 200

        # client_id: from CloudEvent
        client_id  = event.get("clientid") or os.environ.get("CLIENT_ID", "default_client")
        processed  = read(client_key(client_id, "data:processed"))
        if not processed:
            return "No data", 200

        train_data = processed.get("data", [])
        model      = get_model(client_id)

        global_weights = read("global:model:weights")
        if global_weights:
            try:
                if global_weights.get("_model_name", MODEL_NAME) == MODEL_NAME:
                    model.set_weights(global_weights)
            except Exception as e:
                print(f"[{client_id}] Failed to load global weights: {e}", flush=True)

        t0 = time.perf_counter()
    
        #train 
        model.train({"client_id": client_id, "data": train_data})
        
        train_ms = (time.perf_counter() - t0) * 1000.0

        new_weights = model.get_weights()
        new_weights["_model_name"] = MODEL_NAME
        write(client_key(client_id, "model:weights"), new_weights)

        eval_res  = model.evaluate({"client_id": client_id, "data": train_data})
        round_num = incr(client_key(client_id, "round")) - 1
        append_record(client_key(client_id, "metrics"), {
            "round":       round_num,
            "loss_mse":    round(eval_res.get("mse",         0.0), 6),
            "loss_rmse":   round(eval_res.get("rmse",        0.0), 6),
            "accuracy":    round(eval_res.get("accuracy",    0.0), 6),
            "n_samples":   len(train_data),
            "train_ms":    round(train_ms, 1),
            "param_count": eval_res.get("param_count", 0),
            "model":       MODEL_NAME,
            "timestamp":   round(time.time(), 3),
        }, METRICS_LIMIT)
        print(f"[{client_id}] round={round_num} mse={eval_res.get('mse', 0):.4f} train={train_ms:.0f}ms", flush=True)

        local_id = _local_id_for(client_id)
        send_event(
            "sfl.client.weights.ready",
            f"training-{client_id}",
            {"client_id": client_id, "weights": new_weights},
            clientid=client_id,
            localid=local_id,
        )
        return make_response("", 200)

    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
