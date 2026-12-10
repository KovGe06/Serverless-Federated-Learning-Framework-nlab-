"""Közös segédfüggvények az tesztek számára."""
import json
import os
import subprocess
import sys
import threading
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "FrameWork"))
from sfl_framework.models.GRUfl import Model
from sfl_framework.trajectories import list_sequences, load_samples

# RUN: hányadik ismétlés, ilyenkor az eredmények a results/run_<RUN> mappába kerülnek
RUN = os.getenv("RUN")
RESULTS = os.path.join(HERE, "results", f"run_{RUN}") if RUN else os.path.join(HERE, "results")
# OUT: külön mérési sor almappája (pl. flat vagy var), hogy ne írja felül a többi eredményt
if os.getenv("OUT"):
    RESULTS = os.path.join(HERE, "results", os.getenv("OUT"), f"run_{RUN}" if RUN else "")
# FLAT=1: hierarchia nélkül, egyetlen lokális aggregátor küldi vissza a modellt a klienseknek
FLAT = os.getenv("FLAT") == "1"
# MOT=_var: a módosított, változó sebességű felvételek (Tests/vary_mot.py)
MOT = os.getenv("MOT", "")
# ennyi ideig várunk egy kör végére (másodperc)
ROUND_TIMEOUT = int(os.getenv("ROUND_TIMEOUT", "1800"))
TEST_DIR = os.path.join(HERE, "..", "DATA", "mot_test" + MOT)
TRAIN_DIR = os.path.join(HERE, "..", "DATA", "mot_train" + MOT)

EDGE = "kind-sfl-edge"
LOCAL = "kind-sfl-local"
GLOBAL = "kind-sfl-global"
GATEWAY = "http://127.0.0.1:8082"
GATEWAY_HOST = {"Host": "gateway.default.127.0.0.1.sslip.io"}
LOCAL_RECEIVER = "http://127.0.0.1:8081"
LOCAL_RECEIVER_HOST = {"Host": "receiver-local.default.127.0.0.1.sslip.io"}
GLOBAL_RECEIVER = "http://127.0.0.1:8080"
GLOBAL_RECEIVER_HOST = {"Host": "receiver-global.default.127.0.0.1.sslip.io"}
TRAINING_HOST = {"Host": "training.default.127.0.0.1.sslip.io"}


def set_env(context, service, name, value):
    r = subprocess.run(["kubectl", f"--context={context}", "get", "ksvc", service, "-o", "json"],
                       capture_output=True, text=True)
    spec = json.loads(r.stdout)
    envs = spec["spec"]["template"]["spec"]["containers"][0].setdefault("env", [])
    for e in envs:
        if e["name"] == name:
            e["value"] = str(value)
            break
    else:
        envs.append({"name": name, "value": str(value)})
    subprocess.run(["kubectl", f"--context={context}", "apply", "-f", "-"],
                   input=json.dumps(spec), capture_output=True, text=True)


def setup(aggregator, clients, local_aggs):
    if FLAT:
        local_aggs = 1
    per_agg = max(1, clients // local_aggs)
    set_env(EDGE, "preprocessing", "DATA_DIR", "/app/data/mot_train" + MOT)
    if FLAT:
        set_env(LOCAL, "aggregator-local", "MODE", "global")
    else:
        set_env(LOCAL, "aggregator-local", "MODE", "local")
    set_env(EDGE, "training", "MODEL_NAME", "GRUfl")
    set_env(EDGE, "training", "NUM_LOCAL_AGGS", local_aggs)
    set_env(EDGE, "fedbary", "NUM_LOCAL_AGGS", local_aggs)
    set_env(LOCAL, "aggregator-local", "AGGREGATOR_NAME", aggregator)
    set_env(LOCAL, "counter-local", "THRESHOLD", per_agg)
    set_env(LOCAL, "barycenter-local", "THRESHOLD", per_agg)
    set_env(GLOBAL, "aggregator-global", "AGGREGATOR_NAME", aggregator)
    set_env(GLOBAL, "counter-global", "THRESHOLD", local_aggs)
    time.sleep(10)

    requests.delete(f"{GATEWAY}/model", headers=GATEWAY_HOST)
    for c in range(1, clients + 1):
        requests.delete(f"{GATEWAY}/metrics/client-{c}", headers=GATEWAY_HOST, timeout=150)
    clear_aggregators(local_aggs)


def clear_aggregators(local_aggs):
    for i in range(1, local_aggs + 1):
        requests.delete(f"{LOCAL_RECEIVER}/metrics?id=local-agg-{i}", headers=LOCAL_RECEIVER_HOST)
    requests.delete(f"{GLOBAL_RECEIVER}/metrics", headers=GLOBAL_RECEIVER_HOST)


def global_version():
    r = requests.get(f"{GATEWAY}/metrics/client-1", headers=GATEWAY_HOST, timeout=10)
    return r.json()["global_version"]


def send_data(client, clients, extra):
    message = {"client_id": f"client-{client}", "num_clients": clients}
    message.update(extra)
    for attempt in range(5):
        try:
            r = requests.post(f"{GATEWAY}/data", json=message, headers=GATEWAY_HOST, timeout=150)
            if r.status_code in (200, 202):
                return
        except requests.RequestException:
            pass
        time.sleep(5)
    print(f"  client-{client}: nem sikerült elküldeni")


def count_pods():
    """Szolgáltatásonként hány Knative pod fut most (a leálló podok nélkül), mindhárom klaszterben."""
    pods = {}
    for context in (EDGE, LOCAL, GLOBAL):
        r = subprocess.run(["kubectl", f"--context={context}", "get", "pods", "-l", "serving.knative.dev/service",
                            "-o", "custom-columns=S:.metadata.labels.serving\\.knative\\.dev/service,D:.metadata.deletionTimestamp",
                            "--no-headers"], capture_output=True, text=True)
        for line in r.stdout.splitlines():
            service, deleted = line.split()
            if deleted == "<none>":
                pods[service] = pods.get(service, 0) + 1
    return pods


# az utolsó kör alatt szolgáltatásonként egyszerre futó podok legnagyobb száma
round_pods = {}


def watch_pods(stop):
    while not stop.is_set():
        for service, count in count_pods().items():
            round_pods[service] = max(round_pods.get(service, 0), count)
        stop.wait(2)


def run_round(clients, local_aggs, extra=None):
    extra = extra or {}
    for c in range(1, clients + 1):
        requests.delete(f"{GATEWAY}/metrics/client-{c}?round=1", headers=GATEWAY_HOST, timeout=150)
    clear_aggregators(local_aggs)
    time.sleep(3)

    version = global_version()
    round_pods.clear()
    stop = threading.Event()
    watcher = threading.Thread(target=watch_pods, args=(stop,))
    watcher.start()
    start = time.time()
    threads = []
    for c in range(1, clients + 1):
        t = threading.Thread(target=send_data, args=(c, clients, extra.get(c, {})))
        t.start()
        threads.append(t)
    for t in threads:
        t.join()

    seconds = None
    while time.time() - start < ROUND_TIMEOUT:
        if global_version() > version:
            seconds = time.time() - start
            break
        time.sleep(0.5)
    stop.set()
    watcher.join()
    return seconds


def load_test():
    return load_samples(TEST_DIR, list_sequences(TEST_DIR))


def evaluate(model, test_data):
    r = model.evaluate({"data": test_data})
    return {"ade": r["ade"], "fde": r["fde"], "bias_x": r["bias_x"], "bias_y": r["bias_y"]}


def evaluate_global(test_data):
    weights = requests.get(f"{GATEWAY}/model", headers=GATEWAY_HOST, timeout=30).json()
    model = Model()
    model.initialize()
    if weights:
        model.set_weights(weights)
    return evaluate(model, test_data)


def save(name, data):
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, name), "w") as f:
        json.dump(data, f, indent=2)
    print(f"  mentve: {os.path.relpath(os.path.join(RESULTS, name), HERE)}")
