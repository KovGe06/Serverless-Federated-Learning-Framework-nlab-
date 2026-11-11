# A kliens oldalon eltárolja a globális aggregátortól érkező új modellt.
import traceback
from flask import Flask, request
from sfl_framework.valkey_client import write, incr

app = Flask(__name__)


@app.route("/", methods=["POST"])
def update():
    try:
        weights = request.get_json()["weights"]
        write("global:model:weights", weights)
        version = incr("global:model:version")
        print(f"Globális modell, version= {version}", flush=True)
        return "", 200
    except Exception as e:
        traceback.print_exc()
        return str(e), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
