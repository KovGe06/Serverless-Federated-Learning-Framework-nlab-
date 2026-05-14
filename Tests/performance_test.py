#!/usr/bin/env python3
"""
SFL Blackbox Performance Test
Modell / aggregátor független — a keretrendszert méri.

Futtatás:
  python Tests/performance_test.py \
      --model simple_linear --aggregator fed_avg \
      --rounds 5 --clients 4 --local-aggs 2

Mért metrikák:
  • E2E round latency (data submit → global_weights megérkezik)
  • Fázis bontás: preprocessing / training / aggregation+distribution
  • Straggler overhead (FL): utolsó kliens training vége − első kliens submit
  • Cold start delta (Serverless): 1. kör vs. többi átlag

Függőségek: requests, matplotlib, numpy
"""

import argparse
import sys
import threading
import time
from dataclasses import dataclass
from typing import Optional

import matplotlib
matplotlib.use("Agg")  # headless — nem kell display
import matplotlib.pyplot as plt
import numpy as np
import requests

# ── Konfiguráció ──────────────────────────────────────────────────────────────

CLUSTER = {
    "edge":   {"ip": "127.0.0.1", "port": 8082},
    "local":  {"ip": "127.0.0.1", "port": 8081},
    "global": {"ip": "127.0.0.1", "port": 8080},
}

POLL_INTERVAL = 1.0   # másodperc
POLL_TIMEOUT  = 120   # másodperc per kör


# ── URL helpers ───────────────────────────────────────────────────────────────

def _make(cluster: str, service: str):
    c = CLUSTER[cluster]
    return f"http://{c['ip']}:{c['port']}", {"Host": f"{service}.default.127.0.0.1.sslip.io"}

def edge_url(client_id):  return _make("edge",   f"gateway-{client_id}")
def local_url(agg_idx):   return _make("local",  f"receiver-local-agg-{agg_idx}")
def global_url():         return _make("global", "receiver-global")


# ── State management ──────────────────────────────────────────────────────────

def clear_client(client_id: str):
    base, hdr = edge_url(client_id)
    try:
        requests.delete(f"{base}/status/{client_id}", headers=hdr, timeout=5)
    except Exception:
        pass

def clear_aggregators(num_local_aggs: int):
    base, hdr = global_url()
    try:
        requests.delete(f"{base}/status", headers=hdr, timeout=5)
    except Exception:
        pass
    for i in range(1, num_local_aggs + 1):
        base, hdr = local_url(i)
        try:
            requests.delete(f"{base}/status", headers=hdr, timeout=5)
        except Exception:
            pass

def get_status(client_id: str) -> dict:
    base, hdr = edge_url(client_id)
    try:
        r = requests.get(f"{base}/status/{client_id}", headers=hdr, timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {}


# ── Timing adatstruktúra ──────────────────────────────────────────────────────

@dataclass
class ClientTimings:
    client_id: str
    t_submit:          float = 0.0
    t_preprocessed:    Optional[float] = None
    t_local_weights:   Optional[float] = None
    t_global_weights:  Optional[float] = None
    success: bool = False

    def e2e(self) -> Optional[float]:
        return self.t_global_weights - self.t_submit if self.t_global_weights else None

    def phase_preprocess(self) -> Optional[float]:
        if self.t_preprocessed:
            return self.t_preprocessed - self.t_submit
        return None

    def phase_train(self) -> Optional[float]:
        if self.t_local_weights and self.t_preprocessed:
            return self.t_local_weights - self.t_preprocessed
        return None

    def phase_agg_dist(self) -> Optional[float]:
        if self.t_global_weights and self.t_local_weights:
            return self.t_global_weights - self.t_local_weights
        return None


# ── Kliens worker ─────────────────────────────────────────────────────────────

def _run_client(t: ClientTimings):
    base, hdr = edge_url(t.client_id)
    t.t_submit = time.time()

    try:
        r = requests.post(f"{base}/data", json={"val": 1.0}, headers=hdr, timeout=10)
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
        if status.get("preprocessed_data") and t.t_preprocessed is None:
            t.t_preprocessed = now
        if status.get("local_weights") and t.t_local_weights is None:
            t.t_local_weights = now
        if status.get("global_weights"):
            t.t_global_weights = now
            t.success = True
            return
        time.sleep(POLL_INTERVAL)

    print(f"  [{t.client_id}] TIMEOUT ({POLL_TIMEOUT}s)")


# ── Egy FL kör futtatása ──────────────────────────────────────────────────────

def run_round(round_idx: int, client_ids: list, num_local_aggs: int) -> list[ClientTimings]:
    print(f"\n── Round {round_idx} {'─' * 40}")

    for cid in client_ids:
        clear_client(cid)
    clear_aggregators(num_local_aggs)
    time.sleep(2)  # settle

    timings = [ClientTimings(client_id=cid) for cid in client_ids]
    threads = [threading.Thread(target=_run_client, args=(t,), daemon=True) for t in timings]
    for th in threads:
        th.start()
    for th in threads:
        th.join(timeout=POLL_TIMEOUT + 15)

    for t in timings:
        icon = "✓" if t.success else "✗"
        e2e  = f"{t.e2e():.1f}s" if t.e2e() is not None else "N/A"
        print(f"  {icon} {t.client_id}: e2e={e2e}")

    return timings


# ── Eredmény elemzés és plotok ────────────────────────────────────────────────

def _mean(lst) -> Optional[float]:
    vals = [v for v in lst if v is not None]
    return float(np.mean(vals)) if vals else None


def analyze(all_rounds: list[list[ClientTimings]], label: str):
    n = len(all_rounds)

    e2e_per_round      = []
    preproc_per_round  = []
    train_per_round    = []
    agg_per_round      = []
    straggler_per_round = []   # FL-specifikus: szinkronizációs overhead
    success_per_round  = []

    for round_timings in all_rounds:
        ok = [t for t in round_timings if t.success]
        success_per_round.append(len(ok))

        e2e_per_round.append(_mean([t.e2e()           for t in ok]))
        preproc_per_round.append(_mean([t.phase_preprocess() for t in ok]))
        train_per_round.append(_mean([t.phase_train()        for t in ok]))
        agg_per_round.append(_mean([t.phase_agg_dist()       for t in ok]))

        # Straggler: utolsó kliens training befejezés − első kliens submit
        local_ts  = [t.t_local_weights for t in ok if t.t_local_weights]
        submit_ts = [t.t_submit        for t in ok]
        if local_ts and submit_ts:
            straggler_per_round.append(max(local_ts) - min(submit_ts))
        else:
            straggler_per_round.append(None)

    # Cold start delta: 1. kör vs. maradék átlag
    valid_e2e = [v for v in e2e_per_round if v is not None]
    cold_start_delta = None
    if len(valid_e2e) >= 2:
        cold_start_delta = valid_e2e[0] - np.mean(valid_e2e[1:])

    # ── Összesítő tábla ──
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
    print()

    if valid_e2e:
        print(f"  Átlag E2E:    {np.mean(valid_e2e):.2f}s")
        print(f"  Min / Max:    {min(valid_e2e):.2f}s / {max(valid_e2e):.2f}s")
    if cold_start_delta is not None:
        marker = " ← cold start gyanú" if cold_start_delta > 2.0 else ""
        print(f"  Cold start delta: {cold_start_delta:+.2f}s{marker}")
    print()

    _plot(e2e_per_round, preproc_per_round, train_per_round,
          agg_per_round, straggler_per_round, label, n)


def _plot(e2e, preproc, train, agg, straggler, label: str, n_rounds: int):
    rounds = list(range(1, n_rounds + 1))
    has_phases = any(v is not None for v in preproc)

    ncols = 3 if has_phases else 2
    fig, axes = plt.subplots(1, ncols, figsize=(5 * ncols, 5))
    fig.suptitle(f"SFL Performance — {label}", fontsize=13)

    # ── Plot 1: E2E latency (cold start kiemelve) ──
    ax = axes[0]
    valid = [(r, v) for r, v in zip(rounds, e2e) if v is not None]
    if valid:
        xs, ys = zip(*valid)
        colors = ["tab:orange" if i == 1 else "tab:steelblue" for i in xs]
        bars = ax.bar(xs, ys, color=colors, edgecolor="white")
        valid_e2e = [v for v in e2e if v is not None]
        if len(valid_e2e) >= 2 and valid_e2e[0] > np.mean(valid_e2e[1:]) * 1.25:
            bars[0].set_label("1. kör (cold start?)")
            ax.legend(fontsize=8)
    ax.set_xlabel("Round")
    ax.set_ylabel("Idő (s)")
    ax.set_title("E2E Round Latency")
    ax.set_xticks(rounds)

    # ── Plot 2: Straggler / szinkronizációs overhead (FL) ──
    ax = axes[1]
    valid_s = [(r, v) for r, v in zip(rounds, straggler) if v is not None]
    if valid_s:
        xs, ys = zip(*valid_s)
        ax.plot(xs, ys, marker="o", color="tab:red", linewidth=2)
        ax.fill_between(xs, 0, ys, alpha=0.15, color="tab:red")
    ax.set_xlabel("Round")
    ax.set_ylabel("Idő (s)")
    ax.set_title("Straggler / szinkronizációs overhead\n(utolsó training − első submit)")
    ax.set_xticks(rounds)

    # ── Plot 3: Fázis bontás (ha van adat) ──
    if has_phases:
        ax = axes[2]
        def clean(lst): return np.array([v if v is not None else 0.0 for v in lst])
        pp = clean(preproc)
        tr = clean(train)
        ag = clean(agg)
        ax.bar(rounds, pp, label="Preprocessing", color="tab:blue")
        ax.bar(rounds, tr, bottom=pp, label="Training", color="tab:green")
        ax.bar(rounds, ag, bottom=pp + tr, label="Agg + Dist", color="tab:purple")
        ax.set_xlabel("Round")
        ax.set_ylabel("Idő (s)")
        ax.set_title("Fázis bontás (átlag kliensek)")
        ax.legend(fontsize=8)
        ax.set_xticks(rounds)

    plt.tight_layout()
    import os
    out_dir = os.path.dirname(os.path.abspath(__file__))
    fname = os.path.join(out_dir, f"sfl_perf_{label.replace('/', '_').replace(' ', '_')}.png")
    plt.savefig(fname, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Plot mentve: {fname}")


# ── Belépési pont ─────────────────────────────────────────────────────────────

def main():
    p = argparse.ArgumentParser(description="SFL Blackbox Performance Test")
    p.add_argument("--rounds",         type=int,   default=5,       help="FL körök száma")
    p.add_argument("--clients",        type=int,   default=4,       help="Kliensek száma")
    p.add_argument("--local-aggs",     type=int,   default=2,       help="Lokális aggregátorok száma")
    p.add_argument("--model",          type=str,   default="",      help="Modell neve (label-hez)")
    p.add_argument("--aggregator",     type=str,   default="",      help="Aggregátor neve (label-hez)")
    p.add_argument("--poll-interval",  type=float, default=1.0,     help="Polling intervallum (s)")
    p.add_argument("--timeout",        type=int,   default=120,     help="Timeout per kör (s)")
    p.add_argument("--round-gap",      type=int,   default=3,       help="Körök közti szünet (s); >30 cold start-ot idézhet elő")
    args = p.parse_args()

    global POLL_INTERVAL, POLL_TIMEOUT
    POLL_INTERVAL = args.poll_interval
    POLL_TIMEOUT  = args.timeout

    parts = [s for s in [args.model, args.aggregator] if s]
    label = "/".join(parts) if parts else "SFL"

    client_ids = [f"client-{i}" for i in range(1, args.clients + 1)]

    print("SFL PERFORMANCE TEST")
    print(f"  Körök: {args.rounds}  |  Kliensek: {args.clients}  "
          f"|  Lok. agg: {args.local_aggs}  |  Label: {label}")

    all_rounds: list[list[ClientTimings]] = []
    for r in range(1, args.rounds + 1):
        all_rounds.append(run_round(r, client_ids, args.local_aggs))
        if r < args.rounds:
            time.sleep(args.round_gap)

    analyze(all_rounds, label)

    ok_rounds = sum(1 for rnd in all_rounds if all(t.success for t in rnd))
    print(f"Összesítés: {ok_rounds}/{args.rounds} teljes kör sikeres")
    sys.exit(0 if ok_rounds == args.rounds else 1)


if __name__ == "__main__":
    main()
