import os
import traceback
from flask import Flask, request
from sfl_framework.valkey_client import read, agg_key
from sfl_framework.events import send_event

app = Flask(__name__)

LOCAL_ID = os.environ.get("LOCAL_ID", "global-aggregator")


@app.route("/", methods=["POST"])
def update_models():
    try:
        weights = read(agg_key(LOCAL_ID, "aggregated:weights"))
        if not weights:
            return "No model found", 200

        send_event(
            "sfl.model.updated",
            f"updater-{LOCAL_ID}",
            {"weights": weights},
        )
        return "Dispatched", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
