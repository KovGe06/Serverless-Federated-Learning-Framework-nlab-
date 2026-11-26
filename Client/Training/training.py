import json
import os
import time
import traceback
import numpy as np
from diffprivlib.mechanisms import GaussianAnalytic
from flask import Flask, request, jsonify
from sfl_framework.model_wrapper import Model_Wrapper
from sfl_framework.valkey_client import read, write, append_record, incr, client_key
from sfl_framework.events import send_event

app = Flask(__name__)

MODEL_NAME = os.environ.get("MODEL_NAME", "GRUfl")
NUM_LOCAL_AGGS = int(os.environ.get("NUM_LOCAL_AGGS", "1"))
DP_EPSILON = float(os.environ.get("DIFFERENTIAL_PRIVACY_EPSILON", "0"))
DP_DELTA = float(os.environ.get("DIFFERENTIAL_PRIVACY_DELTA", "1e-5"))
DP_CLIP = float(os.environ.get("DIFFERENTIAL_PRIVACY_CLIP_NORM", "1.0"))


def dp(start_weights, new_weights):
    keys = [key for key in new_weights if not key.startswith("_")]
    noise = GaussianAnalytic(epsilon=DP_EPSILON, delta=DP_DELTA, sensitivity=DP_CLIP * len(keys) ** 0.5)
    for key in keys:
        start = np.array(start_weights[key])
        update = np.array(new_weights[key]) - start
        update = update * min(1, DP_CLIP / (np.linalg.norm(update) + 1e-12))
        new_weights[key] = (start + np.vectorize(noise.randomise)(update)).tolist()
    return new_weights


def local_id_for(client_id):
    n = int(client_id.split("-")[1])
    return f"local-agg-{(n - 1) % NUM_LOCAL_AGGS + 1}"


@app.route("/", methods=["POST"])
def train():
    try:
        client_id = request.headers.get("Ce-Clientid")
        processed = read(client_key(client_id, "data:processed"))
        if not processed:
            return "", 200
        train_data = processed["data"]

        model = Model_Wrapper(MODEL_NAME, client_id)
        global_weights = read("global:model:weights")
        if global_weights:
            model.set_weights(global_weights)
        start_weights = model.get_weights()

        time.sleep(processed.get("delay", 0))

        start = time.time()
        model.train({"client_id": client_id, "data": train_data})
        train_ms = (time.time() - start) * 1000

        new_weights = model.get_weights()
        attack = processed.get("attack", 0)
        if attack:
            for key in new_weights:
                if not key.startswith("_"):
                    new_weights[key] = (-attack * np.array(new_weights[key])).tolist()

        if DP_EPSILON > 0:
            new_weights = dp(start_weights, new_weights)
        write(client_key(client_id, "model:weights"), new_weights)

        result = model.evaluate({"data": train_data})
        round_num = incr(client_key(client_id, "round")) - 1
        append_record(client_key(client_id, "metrics"), {
            "round": round_num,
            "loss_mse": result.get("mse", 0),
            "loss_rmse": result.get("mse", 0) ** 0.5,
            "ade_px": result.get("ade", 0),
            "fde_px": result.get("fde", 0),
            "n_samples": len(train_data),
            "train_ms": round(train_ms, 1),
            "weights_kb": round(len(json.dumps(new_weights)) / 1024, 1),
            "model": MODEL_NAME,
            "timestamp": time.time(),
        })
        print(f"[{client_id}] kör={round_num} mse={result.get('mse', 0):.4f} ")

        local_id = local_id_for(client_id)
        send_event("sfl.client.weights.ready", f"training-{client_id}",{"client_id": client_id, "weights": new_weights},clientid=client_id, localid=local_id)
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


@app.route("/predict", methods=["POST"])
def predict():
    model = Model_Wrapper(MODEL_NAME, "inference")
    global_weights = read("global:model:weights")
    if global_weights:
        model.set_weights(global_weights)
    prediction = model.predict(request.get_json())
    return jsonify({"prediction": prediction})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
