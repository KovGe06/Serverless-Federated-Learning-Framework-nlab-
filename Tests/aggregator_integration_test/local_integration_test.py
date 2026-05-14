"""Lokális aggregátor integrációs teszt.

Közvetlenül a receiver Knative Service-t hívja (Host header + Kourier NodePort),
THRESHOLD darab súlyt küld be, majd polling-gal várja az aggregált eredményt.

Futtatás:
    python3 Tests/aggregator_integration_test/local_integration_test.py
    LOCAL_ID=local-agg-2 python3 Tests/aggregator_integration_test/local_integration_test.py
"""
import os
import sys
import time
import requests

LOCAL_ID      = os.getenv("LOCAL_ID", "local-agg-1")
THRESHOLD     = int(os.getenv("THRESHOLD_LOCAL", "2"))
PORT_LOCAL    = int(os.getenv("PORT_LOCAL", "8081"))
POLL_ATTEMPTS = int(os.getenv("POLL_ATTEMPTS", "60"))
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "2"))
TIMEOUT_REQ   = int(os.getenv("REQUEST_TIMEOUT", "60"))

BASE_URL = f"http://127.0.0.1:{PORT_LOCAL}"
HOST     = f"receiver-{LOCAL_ID}.default.127.0.0.1.sslip.io"
HEADERS  = {"Host": HOST}


def receiver(path, method="GET", **kwargs):
    url = f"{BASE_URL}{path}"
    return getattr(requests, method)(url, headers=HEADERS, timeout=TIMEOUT_REQ, **kwargs)


def run_test():
    print(f"Lokális Aggregátor Integrációs Teszt → {LOCAL_ID}")
    print(f"  Célpont : {HOST}:{PORT_LOCAL}")
    print(f"  Threshold: {THRESHOLD}\n")

    # 1. Takarítás
    try:
        r = receiver("/status", "delete")
        print(f"Takarítás: {r.status_code}")
    except Exception as e:
        print(f"Takarítás sikertelen (folytatás): {e}")

    # 2. Súlyok beküldése
    for i in range(THRESHOLD):
        cid = f"test-client-{LOCAL_ID}-{i}"
        payload = {"client_id": cid, "weights": {"slope": [0.5 + i * 0.1], "bias": 0.1 * i}}
        r = receiver("/", "post", json=payload)
        if r.status_code not in (200, 202):
            print(f"HIBA a küldésnél ({cid}): {r.status_code} {r.text}")
            sys.exit(1)
        print(f"  Súly elküldve: {cid}")

    # 3. Polling
    print(f"\nVárakozás az aggregációra...")
    for attempt in range(POLL_ATTEMPTS):
        try:
            status = receiver("/status").json()
            if status.get("result_ready") or status.get("aggregated_model") is not None:
                print(f"\nSIKER ({attempt * POLL_INTERVAL}s) – aggregált modell: {status.get('aggregated_model')}")
                sys.exit(0)
            pending = status.get("pending_count", "?")
            print(f"  {attempt * POLL_INTERVAL}s | {pending}/{THRESHOLD} súly...", end="\r")
        except Exception as e:
            print(f"\nPolling hiba: {e}")
        time.sleep(POLL_INTERVAL)

    print(f"\nTIMEOUT – Az aggregáció nem futott le {POLL_ATTEMPTS * POLL_INTERVAL}s alatt.")
    try:
        print(f"Utolsó státusz: {receiver('/status').json()}")
    except Exception:
        pass
    sys.exit(1)


if __name__ == "__main__":
    run_test()
