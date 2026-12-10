import os
import traceback

import numpy as np
from flask import Flask, request

from sfl_framework import fedbary
from sfl_framework.events import send_event_background
from sfl_framework.valkey_client import hset, hlen, hgetall, read, write, delete, try_lock, agg_key

app = Flask(__name__)

THRESHOLD = int(os.environ.get("THRESHOLD", "2"))
SUPPORT_POINTS = int(os.environ.get("FEDBARY_SUPPORT_POINT_COUNT", "100"))


@app.route("/", methods=["POST"])
def barycenter():
    try:
        message = request.get_json()
        local_id = message["local_id"]
        step = message["step"]
        step_key = agg_key(local_id, f"fedbary:step{step}")
        lock_key = agg_key(local_id, f"fedbary:step{step}:lock")

        last = read(agg_key(local_id, "fedbary:q"))
        if step > 0 and last["step"] != step - 1: 
            return "", 200

        hset(step_key, message["client_id"], {"gamma": message["gamma"], "w_client": message["w_client"]})
        if hlen(step_key) < THRESHOLD or not try_lock(lock_key):
            return "", 200

        try:
            clients = hgetall(step_key)
            if len(clients) < THRESHOLD:
                return "", 200
            if step == 0:
                q = fedbary.random_points(SUPPORT_POINTS, len(message["gamma"][0]), seed=0)
            else:
                q = np.array(last["q"])
            gammas = {client_id: np.array(info["gamma"]) for client_id, info in clients.items()}
            write(agg_key(local_id, "fedbary:q"), {"q": fedbary.update_barycenter(q, list(gammas.values())).tolist(), "step": step})


            for client_id, gamma in gammas.items():
                eta_q, w_server = fedbary.server_distance(q, gamma)
                hset(agg_key(local_id, "fedbary:distance"), client_id, {"step": step, "distance": clients[client_id]["w_client"] + w_server})
                send_event_background("sfl.fedbary", f"barycenter-{local_id}", {"client_id": client_id, "step": step, "eta_q": eta_q.tolist(),"w_server": w_server}, clientid=client_id)
            print(f"[{local_id}] FedBary lépés {step} kész, {len(clients)} kliens", flush=True)
        finally:
            delete(step_key, lock_key)
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
