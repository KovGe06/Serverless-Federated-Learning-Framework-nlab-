import json
import os
import uuid
import redis
import requests
from flask import Flask, request, jsonify
from cloudevents.http import CloudEvent
from cloudevents.conversion import to_structured

app = Flask(__name__)

VALKEY_HOST = os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local")
LOCAL_ID = os.environ.get("LOCAL_ID", "aggregator")
MODE = os.environ.get("MODE", "local")
BROKER_URL = os.environ.get("BROKER_URL", "http://broker-ingress.knative-eventing.svc.cluster.local/default/default")

valkey = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)

PENDING_KEY = f"{LOCAL_ID}:pending_weights"
RESULT_KEY = "global:aggregated:weights" if MODE == "global" else f"{LOCAL_ID}:aggregated:weights"
PROGRESS_KEY = f"{LOCAL_ID}:aggregation_in_progress"
FIRST_WEIGHT_TS_KEY = f"{LOCAL_ID}:first_weight_ts"

def send_cloudevent(event_type, source, data, **extensions):
    event = CloudEvent(
        attributes={
            "type": event_type,
            "source": source,
            "datacontenttype": "application/json",
            **{k: v for k, v in extensions.items()}
        },
        data=data
    )
    headers, body = to_structured(event)
    resp = requests.post(BROKER_URL, data=body, headers=headers)
    print(f"DEBUG: [{LOCAL_ID}] Esemény elküldve ({event_type}), válasz: {resp.status_code}", flush=True)

@app.route("/", methods=["POST"])
def collect_weights():
    try:
        data = request.get_json() or {}
        sender_id = data.get("client_id")
        weights = data.get("weights")

        if not sender_id or weights is None:
            return "Missing client_id or weights", 400

        valkey.hset(PENDING_KEY, sender_id, json.dumps(weights))
        print(f"DEBUG: [{LOCAL_ID}] Súly érkezett: {sender_id}", flush=True)

        send_cloudevent(
            "sfl.weights.received",
            f"receiver-{LOCAL_ID}",
            {"sender_id": sender_id, "receiver_id": LOCAL_ID},
            localid=LOCAL_ID,
        )
        return "", 200
    except Exception as e:
        return str(e), 500

@app.route("/status", methods=["GET", "DELETE"])
def handle_status():
    try:
        if request.method == "DELETE":
            valkey.delete(PENDING_KEY, RESULT_KEY, PROGRESS_KEY, FIRST_WEIGHT_TS_KEY)
            return jsonify({"status": f"cleared {LOCAL_ID}"}), 200

        return jsonify({
            "id": LOCAL_ID,
            "mode": MODE,
            "pending_count": valkey.hlen(PENDING_KEY),
            "pending_senders": list(valkey.hgetall(PENDING_KEY).keys()),
            "result_ready": valkey.exists(RESULT_KEY) == 1,
            "aggregated_model": valkey.get(RESULT_KEY)
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
