import os
import traceback
from flask import Flask, request, jsonify
from sfl_framework.valkey_client import hset, hlen, hgetall, delete, agg_key
from sfl_framework.events import send_event

app = Flask(__name__)

_DEFAULT_LOCAL_ID = os.environ.get("LOCAL_ID", "aggregator")
_MODE = os.environ.get("MODE", "local").lower()


def _get_local_id() -> str:
    if _MODE == "global":
        return _DEFAULT_LOCAL_ID
    return (request.headers.get("Ce-Localid")
            or request.headers.get("ce-localid")
            or _DEFAULT_LOCAL_ID)


def _keys(local_id: str):
    return (
        agg_key(local_id, "pending_weights"),
        agg_key(local_id, "aggregated:weights"),
        agg_key(local_id, "aggregation_in_progress"),
        agg_key(local_id, "first_weight_ts"),
    )


@app.route("/", methods=["POST"])
def collect_weights():
    try:
        local_id  = _get_local_id()
        data      = request.get_json() or {}
        sender_id = data.get("client_id")
        weights   = data.get("weights")
        if not sender_id or weights is None:
            return "Missing client_id or weights", 400

        pending_key = agg_key(local_id, "pending_weights")
        hset(pending_key, sender_id, weights)
        print(f"[{local_id}] Weight received: {sender_id}", flush=True)

        send_event(
            "sfl.weights.received",
            f"receiver-{local_id}",
            {"sender_id": sender_id, "receiver_id": local_id},
            localid=local_id,
        )
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


@app.route("/metrics", methods=["GET", "DELETE"])
def metrics():
    try:
        specific_id = request.args.get("id") or _DEFAULT_LOCAL_ID
        if request.method == "DELETE":
            pending_k, result_k, lock_k, ts_k = _keys(specific_id)
            delete(pending_k, result_k, lock_k, ts_k)
            return jsonify({"status": f"cleared {specific_id}"}), 200
        pending_k = agg_key(specific_id, "pending_weights")
        pending = hgetall(pending_k)
        return jsonify({
            "id":              specific_id,
            "pending_count":   len(pending),
            "pending_senders": list(pending.keys()),
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
