#!/usr/bin/env python3
"""
SFL Blackbox Performance Test
Modell / aggregátor független — a keretrendszert méri.
"""

import argparse
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import requests

CLUSTER = {
    "edge":   {"ip": "127.0.0.1", "port": 8082},
    "local":  {"ip": "127.0.0.1", "port": 8081},
    "global": {"ip": "127.0.0.1", "port": 8080},
}

POLL_INTERVAL = 5.0   # Lassabb polling a deep learning miatt
POLL_TIMEOUT  = 7200  # 2 óra timeout

def _make(cluster: str, service: str):
    c = CLUSTER[cluster]
    return f"http://{c['ip']}:{c['port']}", {"Host": f"{service}.default.127.0.0.1.sslip.io"}

def edge_url(client_id):  return _make("edge",   f"gateway-{client_id}")
def local_url(agg_idx):   return _make("local",  f"receiver-local-agg-{agg_idx}")
def global_url():         return _make("global", "receiver-global")

def clear_client(client_id: str):
    base, hdr = edge_url(client_id)
    try: requests.delete(f"{base}/status/{client_id}", headers=hdr, timeout=5)
    except: pass

def clear_aggregators(num_local_aggs: int):
    base, hdr = global_url()
    try: requests.delete(f"{base}/status", headers=hdr, timeout=5)
    except: pass
    for i in range(1, num_local_aggs + 1):
        base, hdr = local_url(i)
        try: requests.delete(f"{base}/status", headers=hdr, timeout=5)
        except: pass

def get_status(client_id: str) -> dict:
    base, hdr = edge_url(client_id)
    try:
        r = requests.get(f"{base}/status/{client_id}", headers=hdr, timeout=5)
        if r.status_code == 200: return r.json()
    except: pass
    return {}

@dataclass
class ClientTimings:
    client_id: str
    t_submit:          float = 0.0
    t_preprocessed:    Optional[float] = None
    t_local_weights:   Optional[float] = None
    t_global_weights:  Optional[float] = None
    success: bool = False

    def e2e(self): return self.t_global_weights - self.t_submit if self.t_global_weights else None
    def phase_preprocess(self): return self.t_preprocessed - self.t_submit if self.t_preprocessed else None
    def phase_train(self): return self.t_local_weights - self.t_preprocessed if (self.t_local_weights and self.t_preprocessed) else None
    def phase_agg_dist(self): return self.t_global_weights - self.t_local_weights if (self.t_global_weights and self.t_local_weights) else None

# ÚJ: megkapja a round_idx, epochs, batch_size paramétereket!
def _run_client(t: ClientTimings, epochs: int, batch_size: int, total_clients: int, round_idx: int):
    base, hdr = edge_url(t.client_id)
    t.t_submit = time.time()

    print(f"  [{t.client_id}] Instrukciók küldése (valós adatbetöltést helyben végzi)...")
    
    payload = {
        "client_id": t.client_id,
        "num_clients": total_clients,
        "epochs": epochs,
        "batch_size": batch_size,
        "round_idx": round_idx  # Itt adjuk át a kör számát!
    }

    try:
        r = requests.post(f"{base}/data", json=payload, headers=hdr, timeout=10)
        if r.status_code not in (200, 202):
            print(f"  [{t.client_id}] /data hiba: {r.status_code}")
            return
    except Exception as e:
        print(f"  [{t.client_id}] /data kivétel: {e}")
        return

    deadline = time.time() + POLL_TIMEOUT
    while time.time() < deadline:
        status = get_status(t.client_id)
        now = time.time()
        if status.get("preprocessed_data") and t.t_preprocessed is None: t.t_preprocessed = now
        if status.get("local_weights") and t.t_local_weights is None: t.t_local_weights = now
        if status.get("global_weights"):
            t.t_global_weights = now
            t.success = True
            return
        time.sleep(POLL_INTERVAL)

    print(f"  [{t.client_id}] TIMEOUT ({POLL_TIMEOUT}s)")

def run_round(round_idx: int, client_ids: list, num_local_aggs: int, epochs: int, batch_size: int) -> list[ClientTimings]:
    print(f"\n── Round {round_idx} {'─' * 40}")

    for cid in client_ids: clear_client(cid)
    clear_aggregators(num_local_aggs)
    time.sleep(2)

    timings = [ClientTimings(client_id=cid) for cid in client_ids]
    
    # ÚJ: Itt adjuk át az összes argumentumot a szálnak!
    threads = [
        threading.Thread(
            target=_run_client, 
            args=(t, epochs, batch_size, len(client_ids), round_idx), 
            daemon=True
        ) for t in timings
    ]
    
    for th in threads: th.start()
    for th in threads: th.join(timeout=POLL_TIMEOUT + 15)

    for t in timings:
        icon = "✓" if t.success else "✗"
        e2e  = f"{t.e2e():.1f}s" if t.e2e() is not None else "N/A"
        print(f"  {icon} {t.client_id}: e2e={e2e}")

    return timings

def _mean(lst):
    vals = [v for v in lst if v is not None]
    return float(np.mean(vals)) if vals else None

def analyze(all_rounds, label):
    # Elemző kód változatlan
    n = len(all_rounds)
    e2e_per_round = []
    preproc_per_round = []
    train_per_round = []
    agg_per_round = []
    straggler_per_round = []
    success_per_round = []

    for round_timings in all_rounds:
        ok = [t for t in round_timings if t.success]
        success_per_round.append(len(ok))

        e2e_per_round.append(_mean([t.e2e() for t in ok]))
        preproc_per_round.append(_mean([t.phase_preprocess() for t in ok]))
        train_per_round.append(_mean([t.phase_train() for t in ok]))
        agg_per_round.append(_mean([t.phase_agg_dist() for t in ok]))

        local_ts = [t.t_local_weights for t in ok if t.t_local_weights]
        submit_ts = [t.t_submit for t in ok]
        straggler_per_round.append(max(local_ts) - min(submit_ts) if local_ts and submit_ts else None)

    valid_e2e = [v for v in e2e_per_round if v is not None]
    cold_start_delta = valid_e2e[0] - np.mean(valid_e2e[1:]) if len(valid_e2e) >= 2 else None

    n_clients = len(all_rounds[0]) if all_rounds else 0
    print("\n" + "=" * 70)
    print(f"PERFORMANCE ÖSSZESÍTŐ  [{label}]")
    print("=" * 70)
    print(f"{'Kör':<6} {'E2E (s)':<10} {'Preproc':<10} {'Train':<10} {'Agg+Dist':<12} {'Straggler':<12} {'Siker'}")
    print("-" * 70)
    for i in range(n):
        def f(v): return f"{v:.2f}" if v is not None else "N/A"
        print(f"{i+1:<6} {f(e2e_per_round[i]):<10} {f(preproc_per_round[i]):<10} "
              f"{f(train_per_round[i]):<10} {f(agg_per_round[i]):<12} "
              f"{f(straggler_per_round[i]):<12} {success_per_round[i]}/{n_clients}")

def main():
    p = argparse.ArgumentParser(description="SFL Blackbox Performance Test")
    p.add_argument("--rounds",         type=int,   default=5)
    p.add_argument("--clients",        type=int,   default=4)
    p.add_argument("--local-aggs",     type=int,   default=2)
    p.add_argument("--model",          type=str,   default="ResNet_model.py")
    p.add_argument("--aggregator",     type=str,   default="")
    p.add_argument("--poll-interval",  type=float, default=5.0)
    p.add_argument("--timeout",        type=int,   default=7200)
    p.add_argument("--round-gap",      type=int,   default=3)
    p.add_argument("--epochs",         type=int,   default=10) # ÚJ
    p.add_argument("--batch-size",     type=int,   default=32) # ÚJ
    args = p.parse_args()

    global POLL_INTERVAL, POLL_TIMEOUT
    POLL_INTERVAL = args.poll_interval
    POLL_TIMEOUT  = args.timeout

    label = args.model
    client_ids = [f"client-{i}" for i in range(1, args.clients + 1)]

    print("SFL PERFORMANCE TEST (STREAMING MODE)")
    print(f"  Körök: {args.rounds}  |  Kliensek: {args.clients}  |  Epochs: {args.epochs}")

    all_rounds = []
    for r in range(1, args.rounds + 1):
        # ÚJ: Átadjuk az epochs és batch_size paramétereket!
        all_rounds.append(run_round(r, client_ids, args.local_aggs, args.epochs, args.batch_size))
        if r < args.rounds: time.sleep(args.round_gap)

    analyze(all_rounds, label)

if __name__ == "__main__":
    main()