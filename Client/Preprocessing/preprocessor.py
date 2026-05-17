import os
import traceback
from flask import Flask, make_response, request
from sfl_framework.valkey_client import write, client_key
from sfl_framework.events import send_event

app = Flask(__name__)

@app.route("/", methods=["POST"])
def process_data():
    try:
        raw_data = request.json or {}

        client_id = raw_data.get("client_id") or os.environ.get("CLIENT_ID", "default_client")

        if "data" in raw_data and isinstance(raw_data["data"], list):
            data_payload = raw_data["data"]
        else:
            val = float(raw_data.get("val", 1.0))
            data_payload = [[float(i), val + i * 0.1] for i in range(5)]

        write(client_key(client_id, "data:processed"), {"data": data_payload})
        print(f"[{client_id}] Data stored: {len(data_payload)} samples", flush=True)

        send_event("data.preprocessed", "preprocessor", {"status": "ready"}, clientid=client_id)
        return make_response("", 200)
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
