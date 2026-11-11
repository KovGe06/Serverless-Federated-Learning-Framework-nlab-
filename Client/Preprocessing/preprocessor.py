import os
import traceback
from flask import Flask, request
from sfl_framework.valkey_client import write, client_key
from sfl_framework.events import send_event
from sfl_framework.trajectories import client_samples
app = Flask(__name__)

DATA_DIR = os.environ.get("DATA_DIR", "/app/data/mot_train")

@app.route("/", methods=["POST"])
def process_data():
    try:
        message = request.json
        client_id = message["client_id"]

        if "data" in message:
            data_payload = message["data"]
        else:
            # a kliens a saját kameráinak felvételeit tölti be
            client_num = int(client_id.split("-")[1])
            data_payload = client_samples(DATA_DIR, client_num, message["num_clients"])

        write(client_key(client_id, "data:processed"), {"data": data_payload})

        send_event("data.preprocessed", "preprocessor", {"status": "ready"}, clientid=client_id)
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
