import json
import os
import redis
import requests
import traceback
from flask import Flask, make_response, request
from cloudevents.http import CloudEvent
from cloudevents.conversion import to_structured

app = Flask(__name__)

VALKEY_HOST = os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local")
K_SINK = os.environ.get("K_SINK", "http://broker-ingress.knative-eventing.svc.cluster.local/default/default")
CLIENT_ID = os.environ.get("CLIENT_ID", "default_client")

valkey = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)


@app.route("/", methods=["POST"])
def process_data():
    try:
        raw_data = request.json or {}
        print(f"DEBUG: Beérkezett nyers adat: {raw_data}", flush=True)

        client_id = CLIENT_ID

        if "data" in raw_data and isinstance(raw_data["data"], list):
            data_payload = raw_data["data"]
        else:
            #tesztekhez
            val = float(raw_data.get("val", 1.0))
            data_payload = [[float(i), val + i * 0.1] for i in range(5)]

        processed = {"data": data_payload, "status": "normalized"}
        valkey.set(f"{client_id}:data:processed", json.dumps(processed))
        print(f"DEBUG: Adat mentve Valkey-be ({client_id}), minták: {len(data_payload)}", flush=True)

        event = CloudEvent(
            attributes={
                "type": "data.preprocessed",
                "source": "client/preprocessing",
                "datacontenttype": "application/json",
                "clientid": client_id,
            },
            data={"status": "ready"},
        )
        headers, body = to_structured(event)
        resp = requests.post(K_SINK, data=body, headers=headers)
        print(f"DEBUG: Esemény elküldve a brókernek, válasz: {resp.status_code}", flush=True)

        return make_response("", 200)
    except Exception as e:
        print(f"ERROR: {e}", flush=True)
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
