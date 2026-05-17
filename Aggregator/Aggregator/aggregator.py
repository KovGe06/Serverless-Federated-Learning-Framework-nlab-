import os
import traceback
from flask import Flask, request
from sfl_framework.registry import load_aggregator
from sfl_framework.valkey_client import hgetall, write, delete, agg_key
from sfl_framework.events import send_event

app = Flask(__name__)

MODE            = os.environ.get("MODE",            "local").lower()
AGGREGATOR_NAME = os.environ.get("AGGREGATOR_NAME", "fed_avg")

aggregator = load_aggregator(AGGREGATOR_NAME)


@app.route("/", methods=["POST"])
def aggregate():
    try:
        data     = request.get_json() or {}
        local_id = data.get("local_id") or os.environ.get("LOCAL_ID", "aggregator")

        pending_key = agg_key(local_id, "pending_weights")
        result_key  = agg_key(local_id, "aggregated:weights")
        lock_key    = agg_key(local_id, "aggregation_in_progress")

        pending = hgetall(pending_key)
        if not pending:
            return "Nothing to aggregate", 200

        aggregated = aggregator.aggregate(list(pending.values()))

        write(result_key, aggregated)
        delete(pending_key, lock_key)

        if MODE == "global":
            send_event(
                "sfl.model.updated",
                f"aggregator-{local_id}",
                {"weights": aggregated, "aggregator_id": local_id},
                localid=local_id,
            )
        else:
            send_event(
                "sfl.local.weights.aggregated",
                f"aggregator-{local_id}",
                {"client_id": local_id, "weights": aggregated},
                localid=local_id,
            )
        return "", 200
    except Exception as e:
        traceback.print_exc()
        local_id = (request.get_json() or {}).get("local_id") or os.environ.get("LOCAL_ID", "aggregator")
        delete(agg_key(local_id, "aggregation_in_progress"))
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
