import json, os, traceback
import redis
import requests
from flask import Flask, request
from cloudevents.http import CloudEvent
from cloudevents.conversion import to_structured
from sfl_framework.registry import load_aggregator

app = Flask(__name__)

VALKEY_HOST = os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local")
LOCAL_ID = os.environ.get("LOCAL_ID", "aggregator")
MODE = os.environ.get("MODE", "local").lower()
GLOBAL_WEIGHTS_KEY = os.environ.get("GLOBAL_WEIGHTS_KEY", "global:aggregated:weights")
AGGREGATOR_NAME = os.environ.get("AGGREGATOR_NAME", "fed_avg")
BROKER_URL = os.environ.get("BROKER_URL", "http://broker-ingress.knative-eventing.svc.cluster.local/default/default")

valkey = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)
aggregator = load_aggregator(AGGREGATOR_NAME)

PENDING_KEY = f"{LOCAL_ID}:pending_weights"
PROGRESS_KEY = f"{LOCAL_ID}:aggregation_in_progress"
RESULT_KEY = f"{LOCAL_ID}:aggregated:weights"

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
def aggregate():
    try:
        all_weights_raw = valkey.hgetall(PENDING_KEY)
        if not all_weights_raw:
            return "Nothing to aggregate", 200

        weights_list = [json.loads(w) for w in all_weights_raw.values()]
        aggregated_model = aggregator.aggregate(weights_list)

        valkey.set(RESULT_KEY, json.dumps(aggregated_model))
        valkey.delete(PENDING_KEY)
        valkey.delete(PROGRESS_KEY)

        if MODE == "global":
            valkey.set(GLOBAL_WEIGHTS_KEY, json.dumps(aggregated_model))
            send_cloudevent(
                "sfl.model.updated",
                f"aggregator-{LOCAL_ID}",
                {"weights": aggregated_model, "aggregator_id": LOCAL_ID},
                localid=LOCAL_ID,
            )
        else:
            send_cloudevent(
                "sfl.local.weights.aggregated",
                f"aggregator-{LOCAL_ID}",
                {"client_id": LOCAL_ID, "weights": aggregated_model},
                localid=LOCAL_ID,
            )
        return "", 200
    except Exception as e:
        traceback.print_exc()
        valkey.delete(PROGRESS_KEY)
        return str(e), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
