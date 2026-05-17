#!/usr/bin/env python3
"""
Futtatás:
    python3 Tests/test_scalability.py --clients 64 --aggs 8 --rounds 3
    python3 Tests/test_scalability.py --clients 16 --aggs 4 --rounds 5 --model neural_trajectory --aggregator fed_median
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from common import (
    RESULTS_DIR, ROUND_SETTLE, SETTLE_TIME,
    clear_all, clear_global_agg, clear_local_agg, reset_client_round,
    patch_global_threshold, patch_thresholds, patch_model, patch_aggregator,
    run_round,
)


def run(n_clients: int, n_local_aggs: int, n_rounds: int, model: str, aggregator: str = "fed_avg") -> dict:
    clients_per_agg = max(1, n_clients // n_local_aggs)
    client_nums = list(range(1, n_clients + 1))

    print(f"\n{'═'*60}")
    print(f"  SCALE BENCH: {n_clients} kliens × {n_local_aggs} local agg")
    print(f"  Threshold: {clients_per_agg}/agg  |  Körök: {n_rounds}  |  Modell: {model}  |  Agg: {aggregator}")
    print(f"{'═'*60}")

    print("  Config patch ...", flush=True)
    patch_model(model)
    patch_aggregator(aggregator)
    patch_thresholds(n_local_aggs, clients_per_agg)
    patch_global_threshold(n_local_aggs)

    print("  State törlése ...", end=" ", flush=True)
    clear_all([f"client-{i}" for i in client_nums], n_local_aggs)
    time.sleep(SETTLE_TIME)
    print("kész\n")

    print(f"  {'Rd':>3}  {'OK':>8}  {'Avg Lat':>9}  {'Min':>6}  {'Max':>6}  "
          f"{'Straggler':>10}  {'Train':>7}  {'Agg':>7}")
    print("  " + "─" * 65)

    all_latencies = []
    all_train     = []
    all_agg       = []
    all_straggler = []
    total_ok      = 0
    total_cells   = 0
    t_start       = time.time()
    round_records = []

    for rnd in range(n_rounds):
        if rnd > 0:
            for ci in client_nums:
                reset_client_round(f"client-{ci}")
            for i in range(1, n_local_aggs + 1):
                clear_local_agg(i)
            clear_global_agg()
            time.sleep(ROUND_SETTLE)

        results = run_round(client_nums, model, rnd)
        ok      = [r for r in results.values() if r.success]
        lats    = [r.latency_s for r in ok]
        trains  = [r.phase_train() for r in ok if r.phase_train() is not None]
        aggs    = [r.phase_agg()   for r in ok if r.phase_agg()   is not None]

        avg_lat   = sum(lats)   / len(lats)   if lats   else 0.0
        min_lat   = min(lats)                  if lats   else 0.0
        max_lat   = max(lats)                  if lats   else 0.0
        avg_train = sum(trains) / len(trains)  if trains else 0.0
        avg_agg   = sum(aggs)   / len(aggs)    if aggs   else 0.0

        t_trained_list = [r.t_trained for r in ok if r.t_trained]
        t_submit_list  = [r.t_submit  for r in ok]
        straggler = (max(t_trained_list) - min(t_submit_list)) if t_trained_list else 0.0

        all_latencies += lats
        all_train     += trains
        all_agg       += aggs
        all_straggler.append(straggler)
        total_ok    += len(ok)
        total_cells += len(client_nums)

        fail_str = "" if len(ok) == len(client_nums) else f"  FAIL×{len(client_nums)-len(ok)}"
        print(f"  {rnd+1:>3}  {len(ok):>4}/{len(client_nums):<3}  "
              f"{avg_lat:>7.1f}s  {min_lat:>5.1f}s  {max_lat:>5.1f}s  "
              f"{straggler:>9.1f}s  {avg_train:>5.1f}s  {avg_agg:>5.1f}s{fail_str}")

        round_records.append({
            "round": rnd + 1,
            "ok": len(ok), "total": len(client_nums),
            "avg_lat": avg_lat, "min_lat": min_lat, "max_lat": max_lat,
            "straggler": straggler, "avg_train": avg_train, "avg_agg": avg_agg,
        })

    elapsed = time.time() - t_start

    def smean(lst): return sum(lst) / len(lst) if lst else 0.0

    result = {
        "type": "scale",
        "timestamp": datetime.now().isoformat(),
        "n_clients":     n_clients,
        "n_local_aggs":  n_local_aggs,
        "n_rounds":      n_rounds,
        "model":         model,
        "aggregator":    aggregator,
        "success_rate":  total_ok / total_cells if total_cells else 0.0,
        "avg_latency_s": smean(all_latencies),
        "min_latency_s": min(all_latencies) if all_latencies else 0.0,
        "max_latency_s": max(all_latencies) if all_latencies else 0.0,
        "straggler_s":   smean(all_straggler),
        "avg_train_s":   smean(all_train),
        "avg_agg_s":     smean(all_agg),
        "throughput_rps": total_ok / elapsed if elapsed > 0 else 0.0,
        "elapsed_s":     round(elapsed, 1),
        "rounds":        round_records,
    }

    print(f"\n  Összesítő:")
    print(f"    Success rate: {result['success_rate']*100:.0f}%")
    print(f"    Avg E2E lat:  {result['avg_latency_s']:.1f}s  "
          f"(min {result['min_latency_s']:.1f}s  max {result['max_latency_s']:.1f}s)")
    print(f"    Straggler:    {result['straggler_s']:.1f}s")
    print(f"    Throughput:   {result['throughput_rps']:.3f} kliens/s")

    return result


def main():
    p = argparse.ArgumentParser(description="SFL Scale Benchmark")
    p.add_argument("--clients", type=int, required=True, help="Kliensek száma")
    p.add_argument("--aggs",    type=int, required=True, help="Local aggregátorok száma")
    p.add_argument("--rounds",  type=int, default=3,     help="FL körök száma")
    p.add_argument("--model",      type=str, default="linear_regression")
    p.add_argument("--aggregator", type=str, default="fed_avg",
                   help="Aggregátor neve (fed_avg | fed_median | fed_weighted_avg)")
    p.add_argument("--out",        type=str, default=None, help="JSON output fájl (opcionális)")
    args = p.parse_args()

    result = run(args.clients, args.aggs, args.rounds, args.model, args.aggregator)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = args.out or os.path.join(
        RESULTS_DIR, f"scale_{args.clients}cl_{args.aggs}agg_{args.aggregator}_{ts}.json"
    )
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"\n  JSON: {out_path}")

    sys.exit(0 if result["success_rate"] == 1.0 else 1)


if __name__ == "__main__":
    main()
