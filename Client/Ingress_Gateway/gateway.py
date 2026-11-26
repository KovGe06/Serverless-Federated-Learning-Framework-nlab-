from flask import Flask, request, jsonify
from sfl_framework.valkey_client import read, read_raw, delete, read_records, client_key
from sfl_framework.events import send_event

app = Flask(__name__)

ALL_KEYS = ["data:processed", "model:weights", "round", "metrics", "fedbary:result"]
ROUND_KEYS = ["data:processed", "model:weights"]


@app.route("/data", methods=["POST"])
def data():
    message = request.get_json()
    send_event("sfl.data.arrived", "gateway", message, clientid=message["client_id"])
    return jsonify({"status": "accepted"}), 202


@app.route("/metrics/<client_id>", methods=["GET"])
def metrics(client_id):
    rounds = read_records(client_key(client_id, "metrics"))
    return jsonify({
        "client_id": client_id,
        "global_version": int(read_raw("global:model:version") or 0),
        "has_local_weights": read_raw(client_key(client_id, "model:weights")) is not None,
        "rounds": rounds,
        "fedbary": read(client_key(client_id, "fedbary:result")),
    })


@app.route("/metrics/<client_id>", methods=["DELETE"])
def clear(client_id):
    keys = ROUND_KEYS if request.args.get("round") else ALL_KEYS
    delete(*[client_key(client_id, k) for k in keys])
    return jsonify({"status": "cleared"})


@app.route("/model", methods=["GET"])
def get_model():
    # a legfrissebb globális modell (a tesztek ezt értékelik ki a tesztadaton)
    return jsonify(read("global:model:weights") or {})


@app.route("/model", methods=["DELETE"])
def clear_model():
    # új kísérlet előtt: a tanítás újra a kezdeti modellből induljon
    delete("global:model:weights")
    return jsonify({"status": "cleared"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
