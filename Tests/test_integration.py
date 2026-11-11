#!/usr/bin/env python3
""" Futtatás:
    python3 Tests/test_integration.py
    NUM_LOCAL_AGGS=4 python3 Tests/test_integration.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from common import (
    SETTLE_TIME, clear_all, run_round,
    patch_thresholds, patch_global_threshold, patch_model,
)

NUM_LOCAL_AGGS = int(os.getenv("NUM_LOCAL_AGGS", "2"))
CLIENT_NUMS    = [1, 2]
MODEL          = os.getenv("MODEL", "linear_regression")


def main():
    print("═" * 55)
    print("  INTEGRATION SMOKE TEST")
    print(f"  Modell: {MODEL}  |  Kliensek: {[f'client-{i}' for i in CLIENT_NUMS]}")
    print(f"  Local agg-ok: {NUM_LOCAL_AGGS}  |  Threshold: 1")
    print("═" * 55)

    print("\n  Threshold patch ...", end=" ", flush=True)
    patch_model(MODEL)
    patch_thresholds(NUM_LOCAL_AGGS, 1)
    patch_global_threshold(NUM_LOCAL_AGGS)
    print("kész")

    print("  State törlése ...", end=" ", flush=True)
    clear_all([f"client-{i}" for i in CLIENT_NUMS], NUM_LOCAL_AGGS)
    time.sleep(SETTLE_TIME)
    print("kész\n")

    results = run_round(CLIENT_NUMS, MODEL, round_num=0)

    ok   = [r for r in results.values() if r.success]
    fail = [r for r in results.values() if not r.success]

    for r in ok:
        print(f"Sikeres: {r.client_id}: {r.latency_s:.1f}s")
    for r in fail:
        print(f"Sikertelen: {r.client_id}: {r.error}")

    passed = len(fail) == 0
    print(f"\n  Eredmény: {'PASS' if passed else 'FAIL'}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
