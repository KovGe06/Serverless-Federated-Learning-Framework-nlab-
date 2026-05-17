"""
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


def receiver(path, method="get", **kwargs):
    url = f"{BASE_URL}{path}"
    return getattr(requests, method.lower())(url, headers=HEADERS, timeout=TIMEOUT_REQ, **kwargs)


def run_test():
    print(f"Globális Aggregátor Integrációs Teszt")
    print(f"  Célpont : {HOST}:{PORT_GLOBAL}")
    print(f"  Threshold: {THRESHOLD}\n")

    # 1. Takarítás
    try:
        r = receiver("/metrics", "delete")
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
        try:
            r = requests.post(f"{BASE_URL}/", json=payload, headers=HEADERS, timeout=(10, 30))
            if r.status_code not in (200, 202):
                print(f"HIBA a küldésnél ({agg_id}): {r.status_code} {r.text}")
                sys.exit(1)
        except requests.exceptions.ReadTimeout:
            pass
        except Exception as e:
            print(f"HIBA a küldésnél ({agg_id}): {e}")
            sys.exit(1)
        print(f"  Lokális eredmény elküldve: {agg_id}")

    # 3. Polling
    print(f"\nVárakozás a globális aggregációra...")
    for attempt in range(POLL_ATTEMPTS):
        try:
            status = receiver("/metrics").json()
            pending = status.get("pending_count", -1)
            print(f"  {attempt * POLL_INTERVAL}s | {pending}/{THRESHOLD} lokális agg...", end="\r")
            if pending == 0:
                print(f"\nSIKER ({attempt * POLL_INTERVAL}s) – globális aggregáció lefutott")
                sys.exit(0)
        except Exception as e:
            print(f"\nPolling hiba: {e}")
        time.sleep(POLL_INTERVAL)

    print(f"\nTIMEOUT – A globális aggregáció nem futott le {POLL_ATTEMPTS * POLL_INTERVAL}s alatt.")
    try:
        print(f"Utolsó státusz: {receiver('/metrics').json()}")
    except Exception:
        pass
    sys.exit(1)


if __name__ == "__main__":
    run_test()
