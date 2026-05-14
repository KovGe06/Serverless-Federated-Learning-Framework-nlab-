import json
import os
import traceback
import redis
from flask import Flask, request

try:
    from cloudevents.http import from_http
except ImportError:
    from cloudevents.v1.http import from_http

app = Flask(__name__)

VALKEY_HOST = os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local")
CLIENT_ID   = os.environ.get("CLIENT_ID",    "unknown_client")

valkey = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)


@app.route("/", methods=["POST"])
def update_model():
    try:
        event = from_http(request.headers, request.get_data())
        if event["type"] != "sfl.model.updated":
            return "Ignored", 200

        client_id  = CLIENT_ID
        event_data = event.get_data() if hasattr(event, "get_data") else event.data
        if isinstance(event_data, (str, bytes)):
            try:
                event_data = json.loads(event_data)
            except json.JSONDecodeError:
                event_data = {}

        if not isinstance(event_data, dict):
            return "Invalid data format", 400

        global_weights = event_data.get("weights", {})

        pipe = valkey.pipeline()
        pipe.set(f"{client_id}:model:global_weights", json.dumps(global_weights))
        pipe.incr(f"{client_id}:model:global_version")
        pipe.execute()

        version = valkey.get(f"{client_id}:model:global_version")
        print(f"DEBUG: Globális modell frissítve ({client_id}), verzió={version}", flush=True)
        return "Model updated", 200

    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
