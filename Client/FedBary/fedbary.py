import os
import traceback

import numpy as np
from flask import Flask, request

from sfl_framework import fedbary
from sfl_framework.events import send_event_background
from sfl_framework.valkey_client import read, write, client_key
from sfl_framework.trajectories import accelerations

app = Flask(__name__)

NUM_LOCAL_AGGS = int(os.environ.get("NUM_LOCAL_AGGS", "1"))
ITERATIONS = int(os.environ.get("FEDBARY_BARYCENTER_ITERATIONS", "10"))
SUPPORT_POINTS = int(os.environ.get("FEDBARY_SUPPORT_POINT_COUNT", "100"))
MAD_MULTIPLIER = float(os.environ.get("FEDBARY_OUTLIER_MAD_MULTIPLIER", "100"))


def local_id_for(client_id):
    n = int(client_id.split("-")[1])
    return f"local-agg-{(n - 1) % NUM_LOCAL_AGGS + 1}"


def send_gamma(client_id, data, gamma, step):
    eta_p, w_client = fedbary.client_distance(data, gamma)
    write(client_key(client_id, "fedbary:gamma"), {"gamma": gamma.tolist(), "w_client": w_client, "step": step})
    local_id = local_id_for(client_id)
    send_event_background("sfl.fedbary.gamma", f"fedbary-{client_id}", { "client_id": client_id, "local_id": local_id, "step": step, "gamma": gamma.tolist(), "w_client": w_client}, localid=local_id)


@app.route("/", methods=["POST"])
def step():
    try:
        message = request.get_json()
        client_id = message["client_id"]
        processed = read(client_key(client_id, "data:processed"))
        data = accelerations(processed["data"])

        if "eta_q" not in message:
            seed = int(client_id.split("-")[1])
            gamma = fedbary.random_points(SUPPORT_POINTS, data.shape[1], seed)
            send_gamma(client_id, data, gamma, 0)
            return "", 200

        saved = read(client_key(client_id, "fedbary:gamma"))
        if saved["step"] != message["step"]:   # kétszer megérkezett, már feldolgozott lépés
            return "", 200
        gamma = np.array(saved["gamma"])
        eta_q = np.array(message["eta_q"])
        eta_p = fedbary.interpolate(data, gamma)
        gamma = fedbary.update_gamma(eta_p, eta_q)

        next_step = message["step"] + 1
        if next_step < ITERATIONS:
            send_gamma(client_id, data, gamma, next_step)
            return "", 200

        
        removed = fedbary.suspicious(data, eta_q, MAD_MULTIPLIER)
        noisy = set(processed.get("noisy", []))
        result = { "distance": saved["w_client"] + message["w_server"], "n_samples": len(data), "n_removed": len(removed), "n_noisy": len(noisy), "noisy_removed": len(noisy & set(removed))}
        write(client_key(client_id, "fedbary:result"), result)
        print(f"[{client_id}] FedBary kész: {result}", flush=True)

        removed = set(removed)
        processed["data"] = [s for i, s in enumerate(processed["data"]) if i not in removed]
        write(client_key(client_id, "data:processed"), processed)
        send_event_background("data.preprocessed", "fedbary", {"status": "ready"}, clientid=client_id)
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
