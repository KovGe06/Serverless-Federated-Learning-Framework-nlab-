"""Globális aggregátor integrációs teszt.

NUM_LOCAL_AGGS darab lokális aggregátor eredményét szimulálja, majd
polling-gal ellenőrzi, hogy a globális aggregáció lefutott-e.

Futtatás:
    python3 Tests/aggregator_integration_test/global_integration_test.py
"""
import os
import sys
import time
import requests

THRESHOLD     = int(os.getenv("THRESHOLD_GLOBAL", "2"))
PORT_GLOBAL   = int(os.getenv("PORT_GLOBAL", "8080"))
POLL_ATTEMPTS = int(os.getenv("POLL_ATTEMPTS", "60"))
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "2"))
TIMEOUT_REQ   = int(os.getenv("REQUEST_TIMEOUT", "60"))

BASE_URL = f"http://127.0.0.1:{PORT_GLOBAL}"
HOST     = "receiver-global.default.127.0.0.1.sslip.io"
HEADERS  = {"Host": HOST}


def receiver(path, method="GET", **kwargs):
    url = f"{BASE_URL}{path}"
    return getattr(requests, method)(url, headers=HEADERS, timeout=TIMEOUT_REQ, **kwargs)


def run_test():
    print(f"Globális Aggregátor Integrációs Teszt")
    print(f"  Célpont : {HOST}:{PORT_GLOBAL}")
    print(f"  Threshold: {THRESHOLD}\n")

    # 1. Takarítás
    try:
        r = receiver("/status", "delete")
        print(f"Takarítás: {r.status_code}")
    except Exception as e:
        print(f"Takarítás sikertelen (folytatás): {e}")

    # 2. Lokális eredmények beküldése
    for i in range(1, THRESHOLD + 1):
        agg_id = f"local-agg-{i}"
        payload = {
            "client_id": agg_id,
            "weights": {"slope": [0.4 + i * 0.05], "bias": 0.05 * i},
        }
        r = receiver("/", "post", json=payload)
        if r.status_code not in (200, 202):
            print(f"HIBA a küldésnél ({agg_id}): {r.status_code} {r.text}")
            sys.exit(1)
        print(f"  Lokális eredmény elküldve: {agg_id}")

    # 3. Polling
    print(f"\nVárakozás a globális aggregációra...")
    for attempt in range(POLL_ATTEMPTS):
        try:
            status = receiver("/status").json()
            if status.get("result_ready") or status.get("aggregated_model") is not None:
                print(f"\nSIKER ({attempt * POLL_INTERVAL}s) – globális modell: {status.get('aggregated_model')}")
                sys.exit(0)
            pending = status.get("pending_count", "?")
            print(f"  {attempt * POLL_INTERVAL}s | {pending}/{THRESHOLD} lokális agg...", end="\r")
        except Exception as e:
            print(f"\nPolling hiba: {e}")
        time.sleep(POLL_INTERVAL)

    print(f"\nTIMEOUT – A globális aggregáció nem futott le {POLL_ATTEMPTS * POLL_INTERVAL}s alatt.")
    try:
        print(f"Utolsó státusz: {receiver('/status').json()}")
    except Exception:
        pass
    sys.exit(1)


if __name__ == "__main__":
    run_test()
