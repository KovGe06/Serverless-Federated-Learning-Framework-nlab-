"""Közös segédfüggvények az tesztek számára."""

import json
import math
import os
import subprocess
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

import requests

# ── Cluster config ────────────────────────────────────────────────────────────

CLUSTER = {
    "edge":   {"ip": "127.0.0.1", "port": 8082},
    "local":  {"ip": "127.0.0.1", "port": 8081},
    "global": {"ip": "127.0.0.1", "port": 8080},
}

POLL_INTERVAL   = float(os.getenv("POLL_INTERVAL",   "0.5"))
POLL_ATTEMPTS   = int(os.getenv("POLL_ATTEMPTS",     "600"))   # 600 x 0.5 s = 5 perc
GATEWAY_TIMEOUT = int(os.getenv("GATEWAY_TIMEOUT",   "150"))   # a lassú kliens miatt a lánc szinkron
SETTLE_TIME     = int(os.getenv("SETTLE_TIME",       "8"))
ROUND_SETTLE    = int(os.getenv("ROUND_SETTLE",      "3"))

CONTEXT_EDGE   = os.getenv("CTX_EDGE",   "kind-sfl-edge")
CONTEXT_LOCAL  = os.getenv("CTX_LOCAL",  "kind-sfl-local")
CONTEXT_GLOBAL = os.getenv("CTX_GLOBAL", "kind-sfl-global")

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")

# client_id a request body-ban van.

def _url(cluster: str, service: str):
    c = CLUSTER[cluster]
    return f"http://{c['ip']}:{c['port']}", {"Host": f"{service}.default.127.0.0.1.sslip.io"}

def edge_url(client_id=None):  return _url("edge",   "gateway")       
def local_url(idx=None):       return _url("local",  "receiver-local")
def global_url():              return _url("global", "receiver-global")

# ── HTTP helpers ──────────────────────────────────────────────────────────────

def _get(url, headers, timeout=10) -> dict:
    try:
        r = requests.get(url, headers=headers, timeout=timeout)
        return r.json() if r.status_code == 200 else {}
    except Exception as err:
        print(f"\n[HTTP GET HIBA] {url} -> {err}")
        return {}

def _delete(url, headers, timeout=15):
    try:
        requests.delete(url, headers=headers, timeout=timeout)
    except Exception as err:
        print(f"\n[HTTP GET HIBA] {url} -> {err}")
        pass

def _post(url, data, headers, timeout=60) -> int:
    try:
        return requests.post(url, json=data, headers=headers, timeout=timeout).status_code
    except Exception as err:
        print(f"\n[HTTP POST HIBA] {url} -> {err}")
        return 0

# State management

def client_metrics(client_id: str) -> dict:
    base, hdrs = edge_url()   # shared gateway
    return _get(f"{base}/metrics/{client_id}", hdrs)

def clear_client(client_id: str):
    base, hdrs = edge_url()
    _delete(f"{base}/metrics/{client_id}", hdrs, timeout=GATEWAY_TIMEOUT)

def reset_client_round(client_id: str):
    base, hdrs = edge_url()
    _delete(f"{base}/metrics/{client_id}?round=1", hdrs, timeout=GATEWAY_TIMEOUT)

def clear_local_agg(idx: int):
    base, hdrs = local_url()  # shared receiver
    _delete(f"{base}/metrics?id=local-agg-{idx}", hdrs, timeout=15)

def clear_global_agg():
    base, hdrs = global_url()
    _delete(f"{base}/metrics", hdrs, timeout=15)

def clear_global_model():
    base, hdrs = edge_url()
    _delete(f"{base}/model", hdrs)

def clear_all(client_ids: list, num_local_aggs: int):
    clear_global_model()
    for cid in client_ids:
        clear_client(cid)
    for i in range(1, num_local_aggs + 1):
        clear_local_agg(i)
    clear_global_agg()

# ── kubectl patching ──────────────────────────────────────────────────────────

def _kubectl_patch(ctx: str, ksvc: str, env_name: str, env_value: str):
    #Env var patch Knative Service-en: get → modify → apply.
    #A --type=merge kicseréli az egész containers tömböt (image nélkül → admission hiba).
    try:
        # 1. Jelenlegi spec lekérése
        r = subprocess.run(
            ["kubectl", f"--context={ctx}", "get", "ksvc", ksvc, "-o", "json"],
            check=True, capture_output=True, text=True, timeout=30,
        )
        spec = json.loads(r.stdout)

        # 2. Env var módosítása vagy hozzáadása
        envs = spec["spec"]["template"]["spec"]["containers"][0].setdefault("env", [])
        for e in envs:
            if e["name"] == env_name:
                e["value"] = env_value
                break
        else:
            envs.append({"name": env_name, "value": env_value})

        # 3. Apply
        subprocess.run(
            ["kubectl", f"--context={ctx}", "apply", "-f", "-"],
            input=json.dumps(spec), capture_output=True, text=True,
            check=True, timeout=60,
        )
    except subprocess.CalledProcessError as e:
        err = (e.stderr or "").strip()
        print(f"  [patch] WARNING {ksvc} {env_name}: {err}")


def patch_thresholds(num_local_aggs: int, threshold: int):
    _kubectl_patch(CONTEXT_EDGE,  "training",      "NUM_LOCAL_AGGS", str(num_local_aggs))
    _kubectl_patch(CONTEXT_LOCAL, "counter-local", "THRESHOLD",      str(threshold))
    time.sleep(5)
    print(f"  [patch] NUM_LOCAL_AGGS={num_local_aggs}  THRESHOLD={threshold}")


def patch_global_threshold(num_local_aggs: int):
    _kubectl_patch(CONTEXT_GLOBAL, "counter-global", "THRESHOLD", str(num_local_aggs))
    time.sleep(5)
    print(f"  [patch] global counter threshold={num_local_aggs}")


def patch_model(model: str):
    _kubectl_patch(CONTEXT_EDGE, "training", "MODEL_NAME", model)
    time.sleep(8)
    print(f"  [patch] MODEL_NAME={model}")


def patch_aggregator(name: str):
    _kubectl_patch(CONTEXT_LOCAL,  "aggregator-local",  "AGGREGATOR_NAME", name)
    _kubectl_patch(CONTEXT_GLOBAL, "aggregator-global", "AGGREGATOR_NAME", name)
    time.sleep(8)
    print(f"  [patch] AGGREGATOR_NAME={name}")


# Data generators

from generators import PAYLOAD_GENERATORS, linear_payload as _fallback_payload

def make_payload(model: str, n: int = 200, seed: int = 0, **kwargs) -> dict:
    return PAYLOAD_GENERATORS.get(model, _fallback_payload)(n=n, seed=seed, **kwargs)

# Client workers

@dataclass
class ClientResult:
    client_id: str
    success:   bool  = False
    latency_s: float = 0.0
    metric:    dict  = field(default_factory=dict)
    error:     str   = ""
    t_submit:  float = 0.0 #a kiküldés ideje
    t_trained: Optional[float] = None 
    t_global:  Optional[float] = None

    def phase_train(self): return (self.t_trained - self.t_submit) if self.t_trained else None
    def phase_agg(self):   return (self.t_global - self.t_trained) if (self.t_global and self.t_trained) else None


def _run_client(client_num: int, model: str, round_num: int, prev_version: int, out: dict, n_clients: int = 4):
    client_id = f"client-{client_num}"
    base, hdrs = edge_url()
    res = ClientResult(client_id=client_id)
    res.t_submit = time.time()

    payload = make_payload(model, n=200, seed=round_num * 1000 + client_num,
                           round_num=round_num, client_num=client_num, n_clients=n_clients)
    payload["client_id"] = client_id       # shared gateway olvas belőle
    sent = False
    for attempt in range(5):
        sc = _post(f"{base}/data", payload, hdrs, GATEWAY_TIMEOUT)
        if sc in (200, 202):
            sent = True
            break
        time.sleep(5 if attempt else 0)

    if not sent:
        res.error = "data send failed"
        out[client_id] = res
        return

    for _ in range(POLL_ATTEMPTS):
        st = client_metrics(client_id)
        now = time.time()
        if st.get("has_local_weights") and res.t_trained is None:
            res.t_trained = now
        if int(st.get("global_version", 0)) > prev_version:
            res.t_global  = now
            res.success   = True
            res.latency_s = round(now - res.t_submit, 2)
            rounds = st.get("rounds", [])
            res.metric = rounds[-1] if rounds else {}
            out[client_id] = res
            return
        time.sleep(POLL_INTERVAL)

    res.error = "timeout"
    out[client_id] = res


def run_round(client_nums: list, model: str, round_num: int) -> dict:
    prev = {ci: int(client_metrics(f"client-{ci}").get("global_version", 0))
            for ci in client_nums}
    out = {}
    threads = [
        threading.Thread(target=_run_client, args=(ci, model, round_num, prev[ci], out, len(client_nums)), daemon=True)
        for ci in client_nums
    ]
    for t in threads: t.start()
    for t in threads: t.join(timeout=POLL_ATTEMPTS * POLL_INTERVAL + 30)
    for ci in client_nums:
        if f"client-{ci}" not in out:
            out[f"client-{ci}"] = ClientResult(client_id=f"client-{ci}", error="thread timeout")
    return out

