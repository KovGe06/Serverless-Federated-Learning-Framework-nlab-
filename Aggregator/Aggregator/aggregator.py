import os
import traceback
from flask import Flask, request
from sfl_framework.aggregator_wrapper import Aggregator_Wrapper
from sfl_framework.valkey_client import hgetall, write, delete, agg_key
from sfl_framework.events import send_event

app = Flask(__name__)

MODE = os.environ.get("MODE", "local")
AGGREGATOR_NAME = os.environ.get("AGGREGATOR_NAME", "fed_avg")
aggregator = Aggregator_Wrapper(AGGREGATOR_NAME, MODE)


@app.route("/", methods=["POST"])
def aggregate():
    try:
        local_id = request.get_json()["local_id"]
        pending_key = agg_key(local_id, "pending_weights")
        lock_key = agg_key(local_id, "aggregation_in_progress")

        pending = hgetall(pending_key)
        if not pending:
            return "", 200

        aggregated = aggregator.aggregate(list(pending.values()))
        write(agg_key(local_id, "aggregated:weights"), aggregated)
        delete(pending_key)
        if MODE == "global":
            send_event("sfl.model.updated", f"aggregator-{local_id}",{"weights": aggregated}, localid=local_id)
        else:
            send_event("sfl.local.weights.aggregated", f"aggregator-{local_id}",{"client_id": local_id, "weights": aggregated}, localid=local_id)
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500
    finally:
        delete(lock_key)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
