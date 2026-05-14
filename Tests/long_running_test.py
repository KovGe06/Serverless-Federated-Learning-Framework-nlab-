#!/usr/bin/env python3
"""Hosszú távú, multi-round SFL konvergencia teszt metrikákkal.

A clustereken deployolt image-eket teszteli.  Minden round:
  1. Kliensek adat küldése (modell-specifikus generátorral)
  2. Várakozás a globális modell megérkezésére
  3. Metrikák begyűjtése (/metrics/ endpoint)
  4. Round reset (globális modell megőrzése)

Végén convergence plot + szöveges riport.

Futtatás:
    python3 Tests/long_running_test.py
    python3 Tests/long_running_test.py --model neural_trajectory --rounds 50
    python3 Tests/long_running_test.py --model neural_trajectory --aggregator fed_weighted_avg --rounds 30 --clients 2
    python3 Tests/long_running_test.py --model neural_trajectory --generator eth_trajectory --rounds 30   
"""
import argparse
import json
import math
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import requests

# Force line-buffered stdout even when piped to a file
sys.stdout.reconfigure(line_buffering=True)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/Tests")
from generators import GENERATORS

# ─────────────────────────── konfiguráció ────────────────────────────────────

CLUSTER_CONFIG = {
    "sfl-edge":   {"ip": "127.0.0.1", "port": 8082},
    "sfl-local":  {"ip": "127.0.0.1", "port": 8081},
    "sfl-global": {"ip": "127.0.0.1", "port": 8080},
}

NUM_LOCAL_AGGS        = 2
MAX_CLIENTS_PER_LOCAL = 2
TOTAL_CLIENTS         = NUM_LOCAL_AGGS * MAX_CLIENTS_PER_LOCAL  # 4

GATEWAY_TIMEOUT = 60
POLL_INTERVAL   = 2
POLL_ATTEMPTS   = 120   # max 4 perc/round (cold start esetén)

# ─────────────────────────── URL segédek ─────────────────────────────────────

def make_url(cluster, service):
    cfg = CLUSTER_CONFIG[cluster]
    return f"http://{cfg['ip']}:{cfg['port']}", {"Host": f"{service}.default.127.0.0.1.sslip.io"}

def edge_url(client_id):  return make_url("sfl-edge", f"gateway-{client_id}")
def local_url(idx):       return make_url("sfl-local", f"receiver-local-agg-{idx}")
def global_url():         return make_url("sfl-global", "receiver-global")


# ─────────────────────────── kubectl helpers ──────────────────────────────────

def kubectl(context, *args, check=True):
    cmd = ["kubectl", "--context", f"kind-{context}"] + list(args)
    res = subprocess.run(cmd, capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"kubectl error: {res.stderr}")
    return res.stdout.strip()

def patch_env(context, ksvc, env_name, env_value):
    out  = kubectl(context, "get", "ksvc", ksvc, "-o", "json")
    spec = json.loads(out)
    envs = spec["spec"]["template"]["spec"]["containers"][0].get("env", [])
    found = False
    for e in envs:
        if e["name"] == env_name:
            e["value"] = env_value
            found = True
            break
    if not found:
        envs.append({"name": env_name, "value": env_value})
    patch = json.dumps([{"op": "replace",
                         "path": "/spec/template/spec/containers/0/env",
                         "value": envs}])
    kubectl(context, "patch", "ksvc", ksvc, "--type=json", f"-p={patch}")

def wait_ksvc_ready(context, ksvc, timeout=120):
    kubectl(context, "wait", "--for=condition=Ready", f"ksvc/{ksvc}", f"--timeout={timeout}s")

def configure_services(model: str, aggregator: str, clients_per_local: int):
    print(f"  Konfiguráció: model={model}  aggregator={aggregator}  clients/local={clients_per_local}")
    for i in range(1, TOTAL_CLIENTS + 1):
        patch_env("sfl-edge", f"training-client-{i}", "MODEL_NAME", model)
    for i in range(1, NUM_LOCAL_AGGS + 1):
        patch_env("sfl-local",  f"aggregator-local-agg-{i}", "AGGREGATOR_NAME", aggregator)
        patch_env("sfl-local",  f"counter-local-agg-{i}",    "THRESHOLD",       str(clients_per_local))
    patch_env("sfl-global", "aggregator-global", "AGGREGATOR_NAME", aggregator)

    print("  Várakozás az új revisiónokra...", end=" ", flush=True)
    for i in range(1, TOTAL_CLIENTS + 1):
        wait_ksvc_ready("sfl-edge", f"training-client-{i}")
    for i in range(1, NUM_LOCAL_AGGS + 1):
        wait_ksvc_ready("sfl-local", f"aggregator-local-agg-{i}")
        wait_ksvc_ready("sfl-local", f"counter-local-agg-{i}")
    wait_ksvc_ready("sfl-global", "aggregator-global")
    print("kész")


# ─────────────────────────── állapot kezelés ─────────────────────────────────

def full_clean(active_clients: List[int]):
    """Első round előtt: mindent töröl."""
    for i in range(1, NUM_LOCAL_AGGS + 1):
        try:
            base, hdrs = local_url(i)
            requests.delete(f"{base}/status", headers=hdrs, timeout=GATEWAY_TIMEOUT)
        except Exception:
            pass
    try:
        base, hdrs = global_url()
        requests.delete(f"{base}/status", headers=hdrs, timeout=GATEWAY_TIMEOUT)
    except Exception:
        pass
    for ci in active_clients:
        cid = f"client-{ci}"
        try:
            base, hdrs = edge_url(cid)
            requests.delete(f"{base}/status/{cid}", headers=hdrs, timeout=GATEWAY_TIMEOUT)
        except Exception:
            pass
    time.sleep(8)

def round_clean(active_clients: List[int]):
    """Round-ok között: lokális adat törlése, globális modell megőrzése."""
    for i in range(1, NUM_LOCAL_AGGS + 1):
        try:
            base, hdrs = local_url(i)
            requests.delete(f"{base}/status", headers=hdrs, timeout=GATEWAY_TIMEOUT)
        except Exception:
            pass
    try:
        base, hdrs = global_url()
        requests.delete(f"{base}/status", headers=hdrs, timeout=GATEWAY_TIMEOUT)
    except Exception:
        pass
    for ci in active_clients:
        cid = f"client-{ci}"
        try:
            base, hdrs = edge_url(cid)
            requests.delete(f"{base}/round-reset/{cid}", headers=hdrs, timeout=GATEWAY_TIMEOUT)
        except Exception:
            pass
    time.sleep(3)


# ─────────────────────────── egy round futtatása ─────────────────────────────

@dataclass
class RoundClientResult:
    client_id: str
    success:   bool  = False
    latency_s: float = 0.0
    error:     str   = ""

def _get_global_version(ci: int) -> int:
    """Lekéri az aktuális global_version értékét a gateway-ről."""
    cid = f"client-{ci}"
    try:
        base, hdrs = edge_url(cid)
        st = requests.get(f"{base}/status/{cid}", headers=hdrs, timeout=10).json()
        return int(st.get("global_version", 0))
    except Exception:
        return 0


def _run_client_round(ci: int, generator_fn, round_num: int,
                      prev_version: int, results: dict):
    cid   = f"client-{ci}"
    base, hdrs = edge_url(cid)
    t0    = time.time()
    res   = RoundClientResult(client_id=cid)

    try:
        payload = generator_fn(n_samples=200, seed=round_num * 100 + ci)
        sent = False
        for attempt in range(5):
            try:
                r = requests.post(f"{base}/data", json=payload, headers=hdrs, timeout=GATEWAY_TIMEOUT)
                if r.status_code == 202:
                    sent = True
                    break
            except Exception:
                pass
            time.sleep(5)
        if not sent:
            res.error = "Adat küldése sikertelen"
            results[cid] = res
            return

        # Polling: global_version > prev_version (tehát ÚJ globális modell érkezett)
        for _ in range(POLL_ATTEMPTS):
            try:
                status = requests.get(f"{base}/status/{cid}", headers=hdrs, timeout=10).json()
                if int(status.get("global_version", 0)) > prev_version:
                    res.success   = True
                    res.latency_s = round(time.time() - t0, 2)
                    results[cid]  = res
                    return
            except Exception:
                pass
            time.sleep(POLL_INTERVAL)

        res.error = "Timeout"
    except Exception as e:
        res.error = str(e)

    results[cid] = res

def run_round(active_clients: List[int], generator_fn, round_num: int) -> dict:
    # Minden kliens jelenlegi global_version-ját feljegyezzük MIELŐTT adatot küldünk
    prev_versions = {ci: _get_global_version(ci) for ci in active_clients}

    results = {}
    threads = [
        threading.Thread(target=_run_client_round,
                         args=(ci, generator_fn, round_num, prev_versions[ci], results),
                         daemon=True)
        for ci in active_clients
    ]
    for t in threads: t.start()
    for t in threads: t.join()
    return results


# ─────────────────────────── metrikák gyűjtése ───────────────────────────────

def collect_metrics(active_clients: List[int], round_num: int) -> dict:
    """Lekéri az aktuális round metrikáit az összes klienstől."""
    per_client = {}
    for ci in active_clients:
        cid = f"client-{ci}"
        try:
            base, hdrs = edge_url(cid)
            resp = requests.get(f"{base}/metrics/{cid}", headers=hdrs, timeout=15)
            data = resp.json()
            rounds = data.get("rounds", [])
            # Legutolsó bejegyzés (az aktuális round)
            if rounds:
                per_client[cid] = rounds[-1]
        except Exception as e:
            per_client[cid] = {"error": str(e)}
    return per_client


# ─────────────────────────── szöveges progressbar ────────────────────────────

def _bar(loss: float, max_loss: float, width: int = 30) -> str:
    if max_loss <= 0:
        return " " * width
    filled = int(width * min(loss / max_loss, 1.0))
    return "█" * filled + "░" * (width - filled)


# ─────────────────────────── main ────────────────────────────────────────────

def run(model: str, aggregator: str, num_rounds: int,
        clients_per_local: int, output_dir: str, generator: str = ""):

    active_per_local = clients_per_local
    # Client 1,2 → local-agg-1;  Client 3,4 → local-agg-2
    active_clients = list(range(1, active_per_local + 1)) + \
                     list(range(3, 3 + active_per_local))

    generator_name = generator or model
    generator_fn = GENERATORS.get(generator_name)
    if not generator_fn:
        print(f"Nincs generátor a '{generator_name}' névhez. Elérhető: {list(GENERATORS)}")
        sys.exit(1)

    print("=" * 68)
    print(f"  LONG-RUNNING SFL TESZT")
    print(f"  Modell      : {model}")
    if generator_name != model:
        print(f"  Generátor   : {generator_name}")
    print(f"  Aggregátor  : {aggregator}")
    print(f"  Aktív kliens: {active_clients}  ({clients_per_local}/local-agg)")
    print(f"  Roundok     : {num_rounds}")
    print("=" * 68)

    # ── konfiguráció ────────────────────────────────────────────────────
    configure_services(model, aggregator, clients_per_local)

    # ── metrika tárolás ──────────────────────────────────────────────────
    history: List[dict] = []   # [{round, avg_loss, avg_rmse, avg_lat, success}, ...]
    max_loss_seen = 1e-9

    print("\n  Teljes állapottörlés...", end=" ", flush=True)
    full_clean(active_clients)
    print("kész\n", flush=True)

    print(f"  {'Rd':>3}  {'Siker':>7}  {'Átl.loss':>10}  {'RMSE':>8}  "
          f"{'Lat(s)':>7}  Konvergencia", flush=True)
    print("  " + "─" * 64, flush=True)

    for rnd in range(num_rounds):
        if rnd > 0:
            round_clean(active_clients)

        round_results = run_round(active_clients, generator_fn, rnd)

        successes = sum(1 for r in round_results.values() if r.success)
        latencies = [r.latency_s for r in round_results.values() if r.success]
        avg_lat   = sum(latencies) / len(latencies) if latencies else 0.0

        metrics = collect_metrics(active_clients, rnd)
        losses  = [m["loss_mse"]  for m in metrics.values() if "loss_mse"  in m]
        rmses   = [m["loss_rmse"] for m in metrics.values() if "loss_rmse" in m]

        avg_loss = sum(losses) / len(losses) if losses else 0.0
        avg_rmse = sum(rmses)  / len(rmses)  if rmses  else 0.0
        max_loss_seen = max(max_loss_seen, avg_loss)

        row = {
            "round":    rnd,
            "success":  successes,
            "total":    len(active_clients),
            "avg_loss": avg_loss,
            "avg_rmse": avg_rmse,
            "avg_lat":  avg_lat,
            "per_client": {
                cid: {
                    "loss": metrics.get(cid, {}).get("loss_mse", None),
                    "rmse": metrics.get(cid, {}).get("loss_rmse", None),
                    "train_ms": metrics.get(cid, {}).get("train_ms", None),
                    "param_count": metrics.get(cid, {}).get("param_count", None),
                    "ok": round_results[cid].success if cid in round_results else False,
                }
                for cid in [f"client-{ci}" for ci in active_clients]
            },
        }
        history.append(row)

        bar = _bar(avg_loss, max_loss_seen) if math.isfinite(avg_loss) else "?" * 30
        flag = "" if successes == len(active_clients) else " !FAIL"
        print(f"  {rnd+1:>3}  {successes}/{len(active_clients):>4}  "
              f"{avg_loss:>10.5f}  {avg_rmse:>8.5f}  {avg_lat:>7.1f}  {bar}{flag}",
              flush=True)

    # ── összesítő ────────────────────────────────────────────────────────
    print("\n" + "=" * 68)
    losses_all = [r["avg_loss"] for r in history if r["avg_loss"] > 0]
    if len(losses_all) >= 2:
        improvement = (losses_all[0] - losses_all[-1]) / losses_all[0] * 100
        print(f"  Javulás (loss): {losses_all[0]:.5f} → {losses_all[-1]:.5f}"
              f"  ({improvement:+.1f}%)")
    total_ok = sum(r["success"] == r["total"] for r in history)
    print(f"  Teljesen sikeres roundok: {total_ok}/{len(history)}")

    # Param szám (az első klienstől)
    first_per_client = next(iter(history[-1]["per_client"].values()), {})
    pc = first_per_client.get("param_count")
    if pc:
        print(f"  Modell paraméterszám: {pc:,}")
    print("=" * 68)

    # ── mentés JSON-ba ───────────────────────────────────────────────────
    os.makedirs(output_dir, exist_ok=True)
    ts   = time.strftime("%Y%m%d_%H%M%S")
    stem = f"{model}_{aggregator}_{clients_per_local}cl_{num_rounds}r_{ts}"
    json_path = os.path.join(output_dir, f"{stem}.json")
    with open(json_path, "w") as f:
        json.dump({
            "meta": {"model": model, "aggregator": aggregator,
                     "clients_per_local": clients_per_local,
                     "num_rounds": num_rounds,
                     "timestamp": ts},
            "history": history,
        }, f, indent=2)
    print(f"\n  Nyers adatok mentve: {json_path}")

    # ── matplotlib plot ──────────────────────────────────────────────────
    _plot(history, model, aggregator, output_dir, stem)

    failed_rounds = [r["round"] + 1 for r in history if r["success"] < r["total"]]
    if failed_rounds:
        print(f"\n  Sikertelen roundok: {failed_rounds}")
        sys.exit(1)
    sys.exit(0)


# ─────────────────────────── plot ────────────────────────────────────────────

def _plot(history: list, model: str, aggregator: str, output_dir: str, stem: str):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import matplotlib.gridspec as gridspec
    except ImportError:
        print("  (matplotlib nem elérhető, plot kihagyva)")
        return

    rounds      = [r["round"] + 1 for r in history]
    avg_losses  = [r["avg_loss"]   for r in history]
    avg_rmses   = [r["avg_rmse"]   for r in history]
    avg_lats    = [r["avg_lat"]    for r in history]
    success_pct = [100 * r["success"] / max(r["total"], 1) for r in history]

    # Per-kliens loss
    client_losses: Dict[str, List[float]] = {}
    for r in history:
        for cid, info in r["per_client"].items():
            client_losses.setdefault(cid, []).append(info.get("loss") or float("nan"))

    fig = plt.figure(figsize=(14, 10))
    fig.suptitle(
        f"SFL Konvergencia – {model} | {aggregator}",
        fontsize=14, fontweight="bold",
    )
    gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.4, wspace=0.35)

    # ── 1. Átlagos MSE loss ──────────────────────────────────────────────
    ax1 = fig.add_subplot(gs[0, 0])
    ax1.plot(rounds, avg_losses, "b-o", ms=4, lw=1.5, label="Átlag MSE")
    ax1.set_title("Federated Loss (MSE)")
    ax1.set_xlabel("Round")
    ax1.set_ylabel("MSE")
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    # ── 2. RMSE (értelmezhetőbb, ugyanolyan egység mint az adat) ─────────
    ax2 = fig.add_subplot(gs[0, 1])
    ax2.plot(rounds, avg_rmses, "g-s", ms=4, lw=1.5, label="Átlag RMSE")
    ax2.set_title("Federated Loss (RMSE)")
    ax2.set_xlabel("Round")
    ax2.set_ylabel("RMSE")
    ax2.grid(True, alpha=0.3)
    ax2.legend()

    # ── 3. Per-kliens loss ───────────────────────────────────────────────
    ax3 = fig.add_subplot(gs[1, 0])
    colors = plt.cm.tab10.colors
    for idx, (cid, losses) in enumerate(client_losses.items()):
        ax3.plot(rounds, losses,
                 color=colors[idx % len(colors)],
                 alpha=0.7, lw=1.2, label=cid)
    ax3.set_title("Per-kliens MSE Loss")
    ax3.set_xlabel("Round")
    ax3.set_ylabel("MSE")
    ax3.grid(True, alpha=0.3)
    ax3.legend(fontsize=8)

    # ── 4. Round latencia és success rate ───────────────────────────────
    ax4 = fig.add_subplot(gs[1, 1])
    color_lat = "darkorange"
    ax4.plot(rounds, avg_lats, color=color_lat, lw=1.5, label="Latencia (s)")
    ax4.set_xlabel("Round")
    ax4.set_ylabel("Latencia (s)", color=color_lat)
    ax4.tick_params(axis="y", labelcolor=color_lat)
    ax4b = ax4.twinx()
    ax4b.fill_between(rounds, success_pct, alpha=0.2, color="steelblue")
    ax4b.plot(rounds, success_pct, "b--", lw=1, label="Siker %")
    ax4b.set_ylabel("Siker %", color="steelblue")
    ax4b.set_ylim(0, 110)
    ax4b.tick_params(axis="y", labelcolor="steelblue")
    ax4.set_title("Round Latencia & Sikeresség")
    ax4.grid(True, alpha=0.3)
    lines1, labels1 = ax4.get_legend_handles_labels()
    lines2, labels2 = ax4b.get_legend_handles_labels()
    ax4.legend(lines1 + lines2, labels1 + labels2, fontsize=8)

    # Param count annotáció
    pc = None
    for r in reversed(history):
        for info in r["per_client"].values():
            if info.get("param_count"):
                pc = info["param_count"]
                break
        if pc:
            break
    if pc:
        fig.text(0.5, 0.01, f"Modell: {model}  |  Paraméterszám: {pc:,}  |  Aggregátor: {aggregator}",
                 ha="center", fontsize=9, style="italic")

    plot_path = os.path.join(output_dir, f"{stem}.png")
    plt.savefig(plot_path, dpi=120, bbox_inches="tight")
    plt.close()
    print(f"  Plot mentve: {plot_path}")


# ─────────────────────────── CLI ─────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Long-running SFL convergence test")
    parser.add_argument("--model",      default="neural_trajectory",
                        choices=["linear_regression", "polynomial_regression",
                                 "kalman_filter", "constant_velocity",
                                 "neural_trajectory", "pytorch_trajectory"],
                        help="Modell neve (default: neural_trajectory)")
    parser.add_argument("--generator",  default="",
                        choices=[""] + list(GENERATORS),
                        help="Adatgenerátor neve – ha üres, megegyezik a modellel")
    parser.add_argument("--aggregator", default="fed_avg",
                        choices=["fed_avg", "fed_median", "fed_weighted_avg"],
                        help="Aggregátor (default: fed_avg)")
    parser.add_argument("--rounds",     type=int, default=30,
                        help="Roundok száma (default: 30)")
    parser.add_argument("--clients",    type=int, default=2,
                        choices=[1, 2],
                        help="Aktív kliens local aggregátoronként (1 vagy 2, default: 2)")
    parser.add_argument("--output",     default="Tests/results",
                        help="Output könyvtár (default: Tests/results)")
    args = parser.parse_args()

    run(
        model=args.model,
        aggregator=args.aggregator,
        num_rounds=args.rounds,
        clients_per_local=args.clients,
        output_dir=args.output,
        generator=args.generator,
    )
