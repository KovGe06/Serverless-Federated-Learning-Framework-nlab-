import json
import os
import time
import redis
import requests
from flask import Flask, request
from cloudevents.http import CloudEvent
from cloudevents.conversion import to_structured

app = Flask(__name__)

VALKEY_HOST = os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local")
THRESHOLD = int(os.environ.get("THRESHOLD", "1"))
LOCAL_ID = os.environ.get("LOCAL_ID", "aggregator")
AGGREGATION_TIMEOUT_S = int(os.environ.get("AGGREGATION_TIMEOUT_S", "0"))
BROKER_URL = os.environ.get("BROKER_URL", "http://broker-ingress.knative-eventing.svc.cluster.local/default/default")

valkey = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)
PENDING_KEY = f"{LOCAL_ID}:pending_weights"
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
def count():
    try:
        current_count = valkey.hlen(PENDING_KEY)
        print(f"DEBUG: [{LOCAL_ID}] Súlyok: {current_count}/{THRESHOLD}", flush=True)

        should_trigger = current_count >= THRESHOLD

        if not should_trigger and AGGREGATION_TIMEOUT_S > 0 and current_count > 0:
            if not valkey.exists(FIRST_WEIGHT_TS_KEY):
                valkey.set(FIRST_WEIGHT_TS_KEY, str(time.time()))
            first_ts = float(valkey.get(FIRST_WEIGHT_TS_KEY) or time.time())
            elapsed = time.time() - first_ts
            if elapsed >= AGGREGATION_TIMEOUT_S:
                print(f"DEBUG: [{LOCAL_ID}] Timeout ({elapsed:.0f}s), aggregáció {current_count} súllyal.", flush=True)
                should_trigger = True

        if not should_trigger:
            return "Waiting", 200

        # setnx: atomi lock
        if not valkey.setnx(PROGRESS_KEY, "true"):
            print(f"DEBUG: [{LOCAL_ID}] Aggregáció folyamatban.", flush=True)
            return "Aggregation in progress", 200

        valkey.delete(FIRST_WEIGHT_TS_KEY)
        print(f"DEBUG: [{LOCAL_ID}] Aggregáció indul, súlyok: {current_count}", flush=True)

        send_cloudevent(
            "sfl.aggregation.start",
            f"counter-{LOCAL_ID}",
            {"status": "ready", "local_id": LOCAL_ID, "count": current_count},
            localid=LOCAL_ID,
        )
        return "", 200
    except Exception as e:
        print(f"!!! COUNTER HIBA ({LOCAL_ID}): {e}", flush=True)
        return str(e), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
