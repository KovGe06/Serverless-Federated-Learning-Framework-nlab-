import os
import threading
from flask import Flask, request, jsonify
from sfl_framework.valkey_client import read, read_raw, delete, read_records, scan, client_key
from sfl_framework.events import send_event_with_retry

app = Flask(__name__)


_ALL_KEYS   = ["data:processed", "model:weights", "round", "metrics"]
_ROUND_KEYS = ["data:processed", "model:weights"]


def _async_event(event_type: str, data: dict, **extensions):
    threading.Thread(
        target=send_event_with_retry,
        args=(event_type, "edge-node-ingress", data),
        kwargs={"retries": 20, "retry_delay": 5.0, **extensions},
        daemon=True,
    ).start()


# /data

@app.route("/data", methods=["POST"])
def ingress_data():
    data = request.get_json() or {}
    client_id = data.get("client_id") or os.getenv("CLIENT_ID", "unknown_client")
    data["client_id"] = client_id
    _async_event("sfl.data.arrived", data, clientid=client_id)
    return jsonify({"status": "accepted"}), 202


@app.route("/model", methods=["POST"])
def ingress_model():
    data = request.get_json() or {}
    client_id = data.get("client_id") or os.getenv("CLIENT_ID", "unknown_client")
    data["client_id"] = client_id
    _async_event("sfl.model.updated", data, clientid=client_id)
    return jsonify({"status": "accepted"}), 202


# /metrics/

@app.route("/metrics/<client_id>", methods=["GET", "DELETE"])
def metrics(client_id):
    """GET  → returns training metrics + current status (global_version, phase flags).
       DELETE → clears client state.
                ?round=1  keeps the global model so learning continues across rounds.
    """
    try:
        if request.method == "DELETE":
            keys = _ROUND_KEYS if request.args.get("round") else _ALL_KEYS
            delete(*[client_key(client_id, k) for k in keys])
            return jsonify({"status": "cleared"}), 200

        limit  = int(request.args.get("limit", 500))
        rounds = read_records(client_key(client_id, "metrics"), -limit, -1)
        return jsonify({
            "client_id":     client_id,
            "global_version": int(read_raw("global:model:version") or 0),
            "has_data":      read(client_key(client_id, "data:processed")) is not None,
            "has_local_weights":  read(client_key(client_id, "model:weights")) is not None,
            "has_global_weights": read("global:model:weights") is not None,
            "round_count":   len(rounds),
            "rounds":        rounds,
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# /metrics/all
@app.route("/metrics/all", methods=["GET"])
def all_metrics():
    try:
        result = {
            key.rsplit(":metrics", 1)[0]: read_records(key)
            for key in scan("*:metrics")
        }
        return jsonify({"clients": result}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500



if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
