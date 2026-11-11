import os
import time
import traceback
from flask import Flask, request
from sfl_framework.valkey_client import hlen, try_lock, delete, set_once, read_raw, scan, agg_key
from sfl_framework.events import send_event

app = Flask(__name__)

THRESHOLD = int(os.environ.get("THRESHOLD", "1"))
AGGREGATION_TIMEOUT_S = int(os.environ.get("AGGREGATION_TIMEOUT_S", "0"))

#itt kellett az is hogy timeout legyen azért kellett ping source, emiatt nem nagyon skáláződik 0 ára
def check(local_id):
    pending_key = agg_key(local_id, "pending_weights")
    lock_key = agg_key(local_id, "aggregation_in_progress")
    ts_key = agg_key(local_id, "first_weight_ts")


    count = hlen(pending_key)
    if count == 0:
        return

    ready = count >= THRESHOLD
    if not ready and AGGREGATION_TIMEOUT_S > 0:
        set_once(ts_key, str(time.time()))
        waited = time.time() - float(read_raw(ts_key))
        if waited >= AGGREGATION_TIMEOUT_S:
            print(f"[{local_id}] Time out ({waited:.0f}s), aggregating {count} weights", flush=True)
            ready = True

    if not ready or not try_lock(lock_key):
        return

    delete(ts_key)
    send_event("sfl.aggregation.start", f"counter-{local_id}",{"local_id": local_id, "count": count}, localid=local_id)

@app.route("/", methods=["POST"])
def count():
    try:
        data = request.get_json() or {}
        if data.get("timeout_check"):
            for key in scan("*:first_weight_ts"):
                check(key.replace(":first_weight_ts", ""))
        else:
            check(data.get("receiver_id") or os.environ.get("LOCAL_ID", "aggregator"))
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
