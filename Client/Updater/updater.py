import json
import os
import traceback
from flask import Flask, request
from sfl_framework.valkey_client import write, incr

try:
    from cloudevents.http import from_http
except ImportError:
    from cloudevents.v1.http import from_http

app = Flask(__name__)

GLOBAL_WEIGHTS_KEY = "global:model:weights"
GLOBAL_VERSION_KEY = "global:model:version"


@app.route("/", methods=["POST"])
def update_model():
    try:
        event = from_http(request.headers, request.get_data())
        if event["type"] != "sfl.model.updated":
            return "Ignored", 200

        event_data = event.get_data() if hasattr(event, "get_data") else event.data
        if isinstance(event_data, (str, bytes)):
            event_data = json.loads(event_data)
        if not isinstance(event_data, dict):
            return "Invalid data format", 400

        write(GLOBAL_WEIGHTS_KEY, event_data.get("weights", {}))
        version = incr(GLOBAL_VERSION_KEY)
        print(f"[global] Global model updated, version={version}", flush=True)
        return "OK", 200

    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
