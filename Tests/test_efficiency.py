#!/usr/bin/env python3
"""Hatékonysági mérés: hidegindítás (cold start), scale-to-zero és erőforrás-használat.

Minden ismétlésben:
  1. megvárjuk, hogy a kliens oldali szolgáltatások nullára skálázódjanak (üresjárat)
  2. egy FL kör "hidegen" (a podoknak el kell indulniuk)
  3. rögtön utána egy kör "melegen" (a podok még futnak)
Közben 2 másodpercenként mintát veszünk a 3 klaszter CPU és memória használatából
(docker stats a kind node konténerekre) és a futó szolgáltatás-podok számából.

Futtatás:
    python3 Tests/test_efficiency.py
    REPS=3 CLIENTS=8 python3 Tests/test_efficiency.py
Kimenet: Tests/results/efficiency_<idő>.json és efficiency.png
"""
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from common import (
    RESULTS_DIR, ROUND_SETTLE, SETTLE_TIME, CONTEXT_EDGE,
    clear_all, clear_local_agg, clear_global_agg, reset_client_round,
    patch_thresholds, patch_global_threshold, patch_model, patch_aggregator,
    run_round,
)

REPS = int(os.getenv("REPS", "3"))
CLIENTS = int(os.getenv("CLIENTS", "8"))
AGGS = int(os.getenv("AGGS", "2"))
NODES = ["sfl-edge-control-plane", "sfl-local-control-plane", "sfl-global-control-plane"]
CONTEXTS = ["kind-sfl-edge", "kind-sfl-local", "kind-sfl-global"]
EDGE_SERVICES = ["gateway", "preprocessing", "training", "updater-client", "valuation"]

samples = []        # a mérési minták
phase = "setup"     # mit csinál épp a teszt (a mintákhoz írjuk)
running = True


def to_mib(text):
    # "1.2GiB" vagy "512MiB" -> MiB
    text = text.strip()
    if text.endswith("GiB"):
        return float(text[:-3]) * 1024
    if text.endswith("MiB"):
        return float(text[:-3])
    if text.endswith("KiB"):
        return float(text[:-3]) / 1024
    return 0.0


def service_pods(context):
    # a Knative szolgáltatások podjai (a nevükben benne van a "-deployment-")
    r = subprocess.run(["kubectl", f"--context={context}", "get", "pods", "--no-headers"],
                       capture_output=True, text=True)
    count = 0
    for line in r.stdout.splitlines():
        parts = line.split()
        if "-deployment-" in parts[0] and parts[2] == "Running":
            count += 1
    return count


def edge_pods_of(services):
    r = subprocess.run(["kubectl", f"--context={CONTEXT_EDGE}", "get", "pods", "--no-headers"],
                       capture_output=True, text=True)
    count = 0
    for line in r.stdout.splitlines():
        name = line.split()[0]
        for service in services:
            if name.startswith(service + "-") and "-deployment-" in name:
                count += 1
    return count


def sampler():
    t0 = time.time()
    while running:
        r = subprocess.run(["docker", "stats", "--no-stream", "--format",
                            "{{.Name}};{{.CPUPerc}};{{.MemUsage}}"] + NODES,
                           capture_output=True, text=True)
        cpu = 0.0
        mem = 0.0
        for line in r.stdout.splitlines():
            name, cpu_text, mem_text = line.split(";")
            cpu += float(cpu_text.strip("%"))
            mem += to_mib(mem_text.split("/")[0])
        pods = sum(service_pods(c) for c in CONTEXTS)
        samples.append({"t": round(time.time() - t0, 1), "phase": phase,
                        "cpu_percent": cpu, "mem_mib": mem, "pods": pods})
        time.sleep(2)


def wait_for_zero(timeout=600):
    """Megvárja, hogy a kliens oldali szolgáltatásoknak ne legyen podja."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        if edge_pods_of(EDGE_SERVICES) == 0:
            return time.time() - t0
        time.sleep(5)
    return None


def one_round(client_nums, round_num):
    for ci in client_nums:
        reset_client_round(f"client-{ci}")
    for i in range(1, AGGS + 1):
        clear_local_agg(i)
    clear_global_agg()
    time.sleep(ROUND_SETTLE)

    t0 = time.time()
    results = run_round(client_nums, "GRUfl", round_num)
    ok = [r for r in results.values() if r.success]
    return {
        "ok": len(ok),
        "total": len(client_nums),
        "avg_latency_s": sum(r.latency_s for r in ok) / len(ok) if ok else 0.0,
        "max_latency_s": max([r.latency_s for r in ok], default=0.0),
        "round_s": round(time.time() - t0, 1),
    }


def average(values):
    return sum(values) / len(values) if values else 0.0


def summary_of(name):
    part = [s for s in samples if s["phase"] == name]
    return {
        "cpu_avg": average([s["cpu_percent"] for s in part]),
        "cpu_max": max([s["cpu_percent"] for s in part], default=0.0),
        "mem_avg_mib": average([s["mem_mib"] for s in part]),
        "mem_max_mib": max([s["mem_mib"] for s in part], default=0.0),
        "pods_avg": average([s["pods"] for s in part]),
        "pods_max": max([s["pods"] for s in part], default=0),
    }


def plot(result, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = [s["t"] for s in samples]
    fig, axes = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
    axes[0].plot(t, [s["cpu_percent"] for s in samples], color="#2a78d6")
    axes[0].set_ylabel("CPU (%)")
    axes[1].plot(t, [s["mem_mib"] / 1024 for s in samples], color="#eb6834")
    axes[1].set_ylabel("Memória (GiB)")
    axes[2].step(t, [s["pods"] for s in samples], color="#1baf7a", where="post")
    axes[2].set_ylabel("Futó podok")
    axes[2].set_xlabel("idő (s)")

    # a hideg / meleg körök háttérszínnel
    for name, color in [("cold", "#cfe0f5"), ("warm", "#f8dccd")]:
        start = None
        for s in samples + [{"t": t[-1], "phase": ""}]:
            if s["phase"] == name and start is None:
                start = s["t"]
            if s["phase"] != name and start is not None:
                for ax in axes:
                    ax.axvspan(start, s["t"], color=color, alpha=0.6, linewidth=0)
                start = None
    axes[0].set_title(f"Erőforrás-használat ({CLIENTS} kliens, {AGGS} local agg)  "
                      f"kék = hideg kör, narancs = meleg kör")
    for ax in axes:
        ax.grid(axis="y", color="#e5e4dc")
    fig.tight_layout()
    fig.savefig(path, dpi=130)


def main():
    global phase, running
    client_nums = list(range(1, CLIENTS + 1))
    print(f"HATÉKONYSÁG: {CLIENTS} kliens, {AGGS} local agg, {REPS} ismétlés")

    patch_model("GRUfl")
    patch_aggregator("fed_avg")
    patch_thresholds(AGGS, max(1, CLIENTS // AGGS))
    patch_global_threshold(AGGS)
    clear_all([f"client-{i}" for i in client_nums], AGGS)
    time.sleep(SETTLE_TIME)

    thread = threading.Thread(target=sampler, daemon=True)
    thread.start()

    reps = []
    for rep in range(REPS):
        phase = "scale_down"
        print(f"\n[{rep + 1}/{REPS}] várakozás a nullára skálázódásra ...", flush=True)
        waited = wait_for_zero()
        print(f"  nullán van ({waited:.0f} s után)" if waited is not None else "  nem skálázódott le!")

        phase = "idle"
        time.sleep(20)   # üresjárati minták

        phase = "cold"
        cold = one_round(client_nums, rep * 2)
        print(f"  hideg kör:  átl. {cold['avg_latency_s']:.1f} s  ({cold['ok']}/{cold['total']} sikeres)")

        phase = "warm"
        warm = one_round(client_nums, rep * 2 + 1)
        print(f"  meleg kör:  átl. {warm['avg_latency_s']:.1f} s  ({warm['ok']}/{warm['total']} sikeres)")
        reps.append({"cold": cold, "warm": warm, "scale_to_zero_s": waited})

    phase = "scale_down"
    print("\nutolsó leskálázódás ...", flush=True)
    last_wait = wait_for_zero()
    running = False
    thread.join(timeout=30)

    result = {
        "type": "efficiency",
        "timestamp": datetime.now().isoformat(),
        "n_clients": CLIENTS,
        "n_local_aggs": AGGS,
        "reps": reps,
        "cold_avg_latency_s": average([r["cold"]["avg_latency_s"] for r in reps]),
        "warm_avg_latency_s": average([r["warm"]["avg_latency_s"] for r in reps]),
        "scale_to_zero_avg_s": average([r["scale_to_zero_s"] for r in reps if r["scale_to_zero_s"]]
                                       + ([last_wait] if last_wait else [])),
        "idle": summary_of("idle"),
        "cold": summary_of("cold"),
        "warm": summary_of("warm"),
        "samples": samples,
    }

    print("\nÖsszesítő:")
    print(f"  hideg kör átl. késleltetés: {result['cold_avg_latency_s']:.1f} s")
    print(f"  meleg kör átl. késleltetés: {result['warm_avg_latency_s']:.1f} s")
    print(f"  leskálázódás nullára:       {result['scale_to_zero_avg_s']:.0f} s")
    for name in ["idle", "cold", "warm"]:
        s = result[name]
        print(f"  {name:>5}: CPU átl. {s['cpu_avg']:.0f}% (max {s['cpu_max']:.0f}%), "
              f"memória átl. {s['mem_avg_mib'] / 1024:.1f} GiB, podok max {s['pods_max']}")

    os.makedirs(RESULTS_DIR, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(RESULTS_DIR, f"efficiency_{CLIENTS}cl_{ts}.json")
    with open(path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"  JSON: {path}")
    plot(result, os.path.join(RESULTS_DIR, "efficiency.png"))
    print(f"  ábra: {os.path.join(RESULTS_DIR, 'efficiency.png')}")


if __name__ == "__main__":
    main()
