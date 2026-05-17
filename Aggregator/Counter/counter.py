import os
import time
import traceback
from flask import Flask, request
from sfl_framework.valkey_client import hlen, try_lock, delete, set_once, read_raw, agg_key
from sfl_framework.events import send_event

app = Flask(__name__)

THRESHOLD             = int(os.environ.get("THRESHOLD",             "1"))
AGGREGATION_TIMEOUT_S = int(os.environ.get("AGGREGATION_TIMEOUT_S", "0"))


@app.route("/", methods=["POST"])
def count():
    try:
        data     = request.get_json() or {}
        local_id = data.get("receiver_id") or os.environ.get("LOCAL_ID", "aggregator")

        pending_key = agg_key(local_id, "pending_weights")
        lock_key    = agg_key(local_id, "aggregation_in_progress")
        ts_key      = agg_key(local_id, "first_weight_ts")

        current_count = hlen(pending_key)
        print(f"[{local_id}] Weights: {current_count}/{THRESHOLD}", flush=True)

        should_trigger = current_count >= THRESHOLD

        if not should_trigger and AGGREGATION_TIMEOUT_S > 0 and current_count > 0:
            set_once(ts_key, str(time.time()))
            first_ts = read_raw(ts_key)
            if first_ts and (time.time() - float(first_ts)) >= AGGREGATION_TIMEOUT_S:
                print(f"[{local_id}] Timeout triggered with {current_count} weights.", flush=True)
                should_trigger = True

        if not should_trigger:
            return "Waiting", 200

        if not try_lock(lock_key):
            return "Aggregation in progress", 200

        delete(ts_key)
        print(f"[{local_id}] Starting aggregation with {current_count} weights.", flush=True)

        send_event(
            "sfl.aggregation.start",
            f"counter-{local_id}",
            {"status": "ready", "local_id": local_id, "count": current_count},
            localid=local_id,
        )
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
