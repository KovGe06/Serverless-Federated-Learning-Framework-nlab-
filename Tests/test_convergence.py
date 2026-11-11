#!/usr/bin/env python3
"""
Futtatás:
    python3 Tests/test_convergence.py --model linear_regression --aggregator fed_avg --rounds 5
    python3 Tests/test_convergence.py --model GRUfl --aggregator fed_median --clients 1 2
"""
import argparse
import json
import math
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))
from common import (
    RESULTS_DIR, ROUND_SETTLE, SETTLE_TIME,
    clear_all, clear_global_agg, clear_local_agg, reset_client_round,
    patch_thresholds, patch_global_threshold, patch_model, patch_aggregator,
    run_round, client_metrics,
)


def run(model: str, aggregator: str, n_rounds: int, client_nums: list, n_local_aggs: int) -> dict:
    print(f"\n{'═'*55}")
    print(f"  KONVERGENCIA TESZT: {model} / {aggregator}")
    print(f"  Kliensek: {[f'client-{i}' for i in client_nums]}  |  Körök: {n_rounds}")
    print(f"{'═'*55}")

    threshold = max(1, len(client_nums) // n_local_aggs)

    print("  Config patch ...", flush=True)
    patch_model(model)
    patch_aggregator(aggregator)

    print("  Threshold patch ...", end=" ", flush=True)
    patch_thresholds(n_local_aggs, threshold)
    patch_global_threshold(n_local_aggs)
    print("kész")

    print("  State törlése ...", end=" ", flush=True)
    clear_all([f"client-{i}" for i in client_nums], n_local_aggs)
    time.sleep(SETTLE_TIME)
    print("kész\n")

    print(f"  {'Rd':>3}  {'OK':>5}  {'Avg MSE':>10}  {'RMSE':>8}  {'Div':>10}  {'Lat':>7}")
    print("  " + "─" * 55)

    history = []
    max_loss = 1e-9
    total_ok = 0

    for rnd in range(n_rounds):
        if rnd > 0:
            for ci in client_nums:
                reset_client_round(f"client-{ci}")
            for i in range(1, n_local_aggs + 1):
                clear_local_agg(i)
            clear_global_agg()
            time.sleep(ROUND_SETTLE)

        results = run_round(client_nums, model, rnd)
        ok     = [r for r in results.values() if r.success]
        lats   = [r.latency_s for r in ok]
        losses = [r.metric.get("loss_mse", r.metric.get("loss", 0.0)) for r in ok if r.metric]
        rmses  = [r.metric.get("loss_rmse", r.metric.get("accuracy", 0.0)) for r in ok if r.metric]

        avg_loss = sum(losses) / len(losses) if losses else 0.0
        avg_rmse = sum(rmses)  / len(rmses)  if rmses  else 0.0
        avg_lat  = sum(lats)   / len(lats)   if lats   else 0.0
        div = math.sqrt(sum((l - avg_loss) ** 2 for l in losses) / len(losses)) \
              if len(losses) >= 2 else 0.0
        max_loss = max(max_loss, avg_loss + 1e-12)
        total_ok += len(ok)

        rec = {
            "round": rnd + 1,
            "ok": len(ok), "total": len(client_nums),
            "avg_loss": avg_loss, "avg_rmse": avg_rmse,
            "avg_lat": avg_lat, "divergence": div,
        }
        if model == "GRUfl":
            from evaluate import evaluate_global
            rec.update(evaluate_global())
            rec["weights_kb"] = sum(r.metric.get("weights_kb", 0) for r in ok) / max(1, len(ok))
            print(f"       globális modell: ADE={rec['test_ade']:.2f}px  FDE={rec['test_fde']:.2f}px  "
                  f"torzítás=({rec['bias_x']:+.2f}, {rec['bias_y']:+.2f})px  "
                  f"kamerák ADE szórása={rec['camera_ade_std']:.2f}px")
        history.append(rec)

        fail_str = "" if len(ok) == len(client_nums) else f"  FAIL×{len(client_nums)-len(ok)}"
        print(f"  {rnd+1:>3}  {len(ok)}/{len(client_nums):>2}  "
              f"{avg_loss:>10.5f}  {avg_rmse:>8.5f}  {div:>10.5f}  "
              f"{avg_lat:>6.1f}s  {fail_str}")

    # Konvergencia összesítő
    losses_series = [r["avg_loss"] for r in history if r["avg_loss"] > 0]
    if len(losses_series) >= 2:
        pct = (losses_series[0] - losses_series[-1]) / losses_series[0] * 100
        print(f"\n  Konvergencia: {losses_series[0]:.5f} → {losses_series[-1]:.5f}  ({pct:+.1f}%)")

    return {
        "type": "model",
        "timestamp": datetime.now().isoformat(),
        "model": model,
        "aggregator": aggregator,
        "n_rounds": n_rounds,
        "n_clients": len(client_nums),
        "n_local_aggs": n_local_aggs,
        "success_rate": total_ok / (n_rounds * len(client_nums)) if n_rounds else 0.0,
        "history": history,
    }


def main():
    p = argparse.ArgumentParser(description="SFL Model Comparison")
    p.add_argument("--model",      type=str, required=True,
                   help="Modell neve (pl. GRUfl, linear_regression)")
    p.add_argument("--aggregator", type=str, default="fed_avg",
                   help="Aggregátor neve (fed_avg | fed_median | fed_weighted_avg)")
    p.add_argument("--rounds",     type=int, default=30)
    p.add_argument("--clients",    type=int, nargs="+", default=[1, 2],
                   help="Kliens sorszámok, pl. --clients 1 2")
    p.add_argument("--local-aggs", type=int, default=2)
    p.add_argument("--out",        type=str, default=None)
    args = p.parse_args()

    result = run(args.model, args.aggregator, args.rounds, args.clients, args.local_aggs)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = args.out or os.path.join(RESULTS_DIR, f"model_{args.model}_{args.aggregator}_{ts}.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"\n  JSON: {out_path}")

    sys.exit(0 if result["success_rate"] == 1.0 else 1)


if __name__ == "__main__":
    main()
