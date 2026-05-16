import json, os, time, uuid, traceback
import redis
import requests
from flask import Flask, request, make_response
from cloudevents.http import from_http, CloudEvent # type: ignore
from cloudevents.conversion import to_structured # type: ignore
from sfl_framework import Model_Wrapper

app = Flask(__name__)

VALKEY_HOST    = os.environ.get("VALKEY_HOST",  "valkey.default.svc.cluster.local")
MODEL_NAME     = os.environ.get("MODEL_NAME",   "linear_regression")
CLIENT_ID_ENV  = os.environ.get("CLIENT_ID",    "default_client")
BROKER_URL     = os.environ.get("BROKER_URL",   "http://broker-ingress.knative-eventing.svc.cluster.local/default/default")
METRICS_LIMIT  = int(os.environ.get("METRICS_LIMIT", "200"))   # Valkey listában tárolt max round

valkey    = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)
node_cache: dict = {}


def get_model(client_id: str) -> Model_Wrapper:
    key = f"{client_id}:{MODEL_NAME}"
    if key not in node_cache:
        node_cache[key] = Model_Wrapper(model_name=MODEL_NAME, node_id=client_id)
    return node_cache[key]


def send_cloudevent(event_type: str, source: str, data: dict, **extensions):
    event = CloudEvent(
        attributes={
            "type": event_type,
            "source": source,
            "datacontenttype": "application/json",
            **{k: v for k, v in extensions.items()},
        },
        data=data,
    )
    headers, body = to_structured(event)
    resp = requests.post(BROKER_URL, data=body, headers=headers)
    print(f"DEBUG: Esemény elküldve ({event_type}), válasz: {resp.status_code}", flush=True)



def _store_metrics(client_id: str, loss: float, rmse: float,
                   n_samples: int, train_ms: float, param_count: int):
    """Valkey listába menti az aktuális round metrikáit (idő szerinti sorrend)."""
    round_num = valkey.incr(f"{client_id}:round") - 1
    record = json.dumps({
        "round":       round_num,
        "loss_mse":    round(loss, 6),
        "loss_rmse":   round(rmse, 6),
        "n_samples":   n_samples,
        "train_ms":    round(train_ms, 1),
        "param_count": param_count,
        "model":       MODEL_NAME,
        "timestamp":   round(time.time(), 3),
    })
    pipe = valkey.pipeline()
    pipe.rpush(f"{client_id}:metrics", record)
    pipe.ltrim(f"{client_id}:metrics", -METRICS_LIMIT, -1)   # legutóbbi N round
    pipe.execute()
    print(f"DEBUG: Metrika mentve – round={round_num} loss={loss:.4f} "
          f"rmse={rmse:.4f} train={train_ms:.0f}ms", flush=True)



@app.route("/", methods=["POST"])
def train():
    try:
        event = from_http(request.headers, request.get_data())
        if event["type"] != "data.preprocessed":
            return "Ignored", 200

        client_id = CLIENT_ID_ENV
        processed_str = valkey.get(f"{client_id}:data:processed")
        if not processed_str:
            return "No data", 200

        processed    = json.loads(processed_str)
        train_data   = processed.get("data", [])
        model        = get_model(client_id)

        # Globális súlyok betöltése
        gw_str = valkey.get(f"{client_id}:model:global_weights")
        if gw_str:
            try:
                gw = json.loads(gw_str)
                if gw.get("_model_name", MODEL_NAME) == MODEL_NAME:
                    model.set_weights(gw)
                else:
                    print(f"DEBUG: Globális súlyok kihagyva eltérő modell: "
                          f"{gw.get('_model_name')} != {MODEL_NAME}", flush=True)
            except Exception as e:
                print(f"DEBUG: Globális súlyok betöltése sikertelen: {e}", flush=True)

        t0 = time.perf_counter()
        model.train({"client_id": client_id, "data": train_data})
        train_ms = (time.perf_counter() - t0) * 1000.0

        new_weights = model.get_weights()
        new_weights["_model_name"] = MODEL_NAME
        valkey.set(f"{client_id}:model:weights", json.dumps(new_weights))
        model.evaluate()
        # Loss számítása és metrika mentés
        eval_res    = model.evaluate({"client_id": client_id, "data": train_data})
        loss_mse    = eval_res.get("mse",         0.0)
        loss_rmse   = eval_res.get("rmse",        0.0)
        param_count = eval_res.get("param_count", 0)
        _store_metrics(client_id, loss_mse, loss_rmse,
                       len(train_data), train_ms, param_count)

        # Súlyok küldése az aggregátornak
        send_cloudevent(
            "sfl.client.weights.ready",
            f"training-{client_id}",
            {"client_id": client_id, "weights": new_weights},
            clientid=client_id,
        )
        return make_response("", 200)

    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
