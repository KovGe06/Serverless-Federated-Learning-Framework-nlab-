import json
import os
import time
import threading
import traceback
import uuid
import redis
import requests
from flask import Flask, request

app = Flask(__name__)

VALKEY_HOST = os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local")
CLIENT_URLS_RAW = os.environ.get("CLIENT_URLS", "")
CLIENT_URLS = [u.strip() for u in CLIENT_URLS_RAW.split(",") if u.strip()]
LOCAL_ID = os.environ.get("LOCAL_ID", "global-aggregator")

valkey = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)

def fire_to_client(url, host_header, payload, client_id):
    def _send():
        headers = {
            "Ce-Specversion": "1.0",
            "Ce-Type": "sfl.model.updated",
            "Ce-Source": f"aggregator-{LOCAL_ID}",
            "Ce-Id": str(uuid.uuid4()),
            "Content-Type": "application/json",
        }
        if host_header:
            headers["Host"] = host_header
        for attempt in range(10):
            try:
                r = requests.post(url, json=payload, headers=headers, timeout=30)
                if r.status_code in (200, 202):
                    print(f"[{LOCAL_ID}] Siker: {client_id}")
                    return
                print(f"[{LOCAL_ID}] {client_id}: {r.status_code}, retry {attempt+1}/10")
            except Exception as e:
                print(f"[{LOCAL_ID}] {client_id} retry {attempt+1}/10: {e}")
            time.sleep(3)
    threading.Thread(target=_send, daemon=True).start()

@app.route("/", methods=["POST"])
def update_models():
    print(f"DEBUG: [{LOCAL_ID}] Updater aktiválva!", flush=True)
    try:
        model_weights_str = valkey.get(f"{LOCAL_ID}:aggregated:weights")
        if not model_weights_str:
            print(f"DEBUG: [{LOCAL_ID}] Nincs modell!", flush=True)
            return "No model found", 200

        weights = json.loads(model_weights_str)
        print(f"DEBUG: [{LOCAL_ID}] Küldés {len(CLIENT_URLS)} kliensnek...", flush=True)

        for entry in CLIENT_URLS:
            parts = entry.split("|")
            url         = parts[0].strip()
            client_id   = parts[1].strip() if len(parts) > 1 else "unknown"
            host_header = parts[2].strip() if len(parts) > 2 else None

            fire_to_client(
                url=url,
                host_header=host_header,
                payload={"message": "update", "weights": weights, "client_id": client_id},
                client_id=client_id
            )

        return "Update dispatched", 200  # Azonnal visszatér, nem vár a kliensekre
    except Exception as e:
        traceback.print_exc()
        return str(e), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)