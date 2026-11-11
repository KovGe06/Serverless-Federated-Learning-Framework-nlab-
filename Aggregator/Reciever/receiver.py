import os
import traceback
from flask import Flask, request, jsonify
from sfl_framework.valkey_client import hset, hgetall, delete, agg_key
from sfl_framework.events import send_event

app = Flask(__name__)

LOCAL_ID = os.environ.get("LOCAL_ID", "aggregator")
MODE = os.environ.get("MODE", "local")
ALL_KEYS = ["pending_weights", "aggregated:weights", "aggregation_in_progress", "first_weight_ts"]


@app.route("/", methods=["POST"])
def receive():
    try:
        local_id = LOCAL_ID
        if MODE == "local":
            local_id = request.headers.get("Ce-Localid", LOCAL_ID)

        message = request.get_json()
        hset(agg_key(local_id, "pending_weights"), message["client_id"], message["weights"])

        send_event("sfl.weights.received", f"receiver-{local_id}",
                   {"sender_id": message["client_id"], "receiver_id": local_id},
                   localid=local_id)
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


@app.route("/metrics", methods=["GET"])
def metrics():
    local_id = request.args.get("id") or LOCAL_ID
    return jsonify({
        "id": local_id,
        "pending": list(hgetall(agg_key(local_id, "pending_weights")).keys()),
    })


@app.route("/metrics", methods=["DELETE"])
def clear():
    local_id = request.args.get("id") or LOCAL_ID
    delete(*[agg_key(local_id, key) for key in ALL_KEYS])
    return jsonify({"status": "cleared"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
