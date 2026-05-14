import json, os, time, uuid, threading
import redis
import requests
from flask import Flask, request, jsonify

app = Flask(__name__)

BROKER_URL   = os.getenv("K_SINK",       "http://broker-ingress.knative-eventing.svc.cluster.local/default/default")
CLIENT_ID    = os.getenv("CLIENT_ID",    "unknown_client")
VALKEY_HOST  = os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local")

valkey = redis.Redis(host=VALKEY_HOST, port=6379, decode_responses=True)


def send_to_broker(data: dict, headers: dict):
    for attempt in range(20):
        try:
            r = requests.post(BROKER_URL, json=data, headers=headers, timeout=60)
            if r.status_code < 300:
                return
            print(f"[BROKER RETRY {attempt+1}/20] status={r.status_code}", flush=True)
        except Exception as e:
            print(f"[BROKER RETRY {attempt+1}/20] {e}", flush=True)
        time.sleep(5)


# /data erre az URL-re kell jönnie minden adatnak  data.arrived trigger
@app.route("/data", methods=["POST"])
def ingress_data():
    data = request.get_json() or {}
    data["client_id"] = CLIENT_ID
    headers = {
        "Ce-Id":          str(uuid.uuid4()),
        "Ce-Specversion": "1.0",
        "Ce-Type":        "sfl.data.arrived",
        "Ce-Clientid":    CLIENT_ID,
        "Ce-Source":      "edge-node-ingress",
        "Content-Type":   "application/json",
    }
    threading.Thread(target=send_to_broker, args=(data, headers), daemon=True).start()
    return jsonify({"status": "accepted_async", "event": "sfl.data.arrived"}), 202


# /model erre az URL-re érkezik a globális modell paraméterek
@app.route("/model", methods=["POST"])
def ingress_model():
    data = request.get_json() or {}
    data["client_id"] = CLIENT_ID
    headers = {
        "Ce-Id":          str(uuid.uuid4()),
        "Ce-Specversion": "1.0",
        "Ce-Type":        "sfl.model.updated",
        "Ce-Clientid":    CLIENT_ID,
        "Ce-Source":      "edge-node-ingress",
        "Content-Type":   "application/json",
    }
    threading.Thread(target=send_to_broker, args=(data, headers), daemon=True).start()
    return jsonify({"status": "accepted_async", "event": "sfl.model.updated"}), 202


# /status valkey elérése a tesztekhez
@app.route("/status/<client_id>", methods=["GET", "DELETE"])
def handle_status(client_id):
    try:
        if request.method == "DELETE":
            valkey.delete(
                f"{client_id}:data:processed",
                f"{client_id}:model:weights",
                f"{client_id}:model:global_weights",
                f"{client_id}:model:global_version",
                f"{client_id}:round",
                f"{client_id}:metrics",
            )
            return jsonify({"status": "cleared"}), 200

        return jsonify({
            "preprocessed_data": valkey.get(f"{client_id}:data:processed"),
            "local_weights":     valkey.get(f"{client_id}:model:weights"),
            "global_weights":    valkey.get(f"{client_id}:model:global_weights"),
            "global_version":    int(valkey.get(f"{client_id}:model:global_version") or 0),
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# /round-reset/<client_id>

@app.route("/round-reset/<client_id>", methods=["DELETE"])
def round_reset(client_id):
    try:
        valkey.delete(
            f"{client_id}:data:processed",
            f"{client_id}:model:weights",
        )
        return jsonify({"status": "round_reset", "client_id": client_id}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# /metrics/<client_id> 

@app.route("/metrics/<client_id>", methods=["GET"])
def get_metrics(client_id):
    try:
        limit = int(request.args.get("limit", 500))
        raw   = valkey.lrange(f"{client_id}:metrics", -limit, -1)
        rounds = []
        for r in raw:
            try:
                rounds.append(json.loads(r))
            except Exception:
                pass
        return jsonify({
            "client_id":   client_id,
            "round_count": len(rounds),
            "rounds":      rounds,
        }), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# /metrics/all 

@app.route("/metrics/all", methods=["GET"])
def get_all_metrics():
    try:
        pattern = "*:metrics"
        keys    = valkey.keys(pattern)
        per_client = {}
        for key in keys:
            cid  = key.rsplit(":metrics", 1)[0]
            raw  = valkey.lrange(key, 0, -1)
            per_client[cid] = [json.loads(r) for r in raw if r]

        return jsonify({"clients": per_client}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
