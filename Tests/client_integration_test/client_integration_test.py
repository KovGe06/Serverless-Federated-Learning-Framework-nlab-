"""Kliens oldali integrációs teszt.

Egyetlen kliens teljes pipeline-ját teszteli:
  Gateway → Preprocessing → Training → (szimulált) Globális frissítés → Updater

Futtatás:
    python3 Tests/client_integration_test/client_integration_test.py
    CLIENT_ID=client-2 python3 Tests/client_integration_test/client_integration_test.py
"""
import json
import os
import sys
import time
import requests

CLIENT_ID     = os.getenv("CLIENT_ID", "client-1")
PORT_EDGE     = int(os.getenv("PORT_EDGE", "8082"))
ROUNDS        = int(os.getenv("ROUNDS", "3"))
TIMEOUT_REQ   = int(os.getenv("REQUEST_TIMEOUT", "60"))
POLL_ATTEMPTS = int(os.getenv("POLL_ATTEMPTS", "30"))

BASE_URL = f"http://127.0.0.1:{PORT_EDGE}"
HOST     = f"gateway-{CLIENT_ID}.default.127.0.0.1.sslip.io"
HEADERS  = {"Host": HOST}


def gw(path, method="GET", **kwargs):
    return getattr(requests, method)(f"{BASE_URL}{path}", headers=HEADERS, timeout=TIMEOUT_REQ, **kwargs)


def get_status():
    try:
        return gw(f"/status/{CLIENT_ID}").json()
    except Exception:
        return {}


def clear():
    try:
        gw(f"/status/{CLIENT_ID}", "delete")
    except Exception:
        pass


def run_test():
    print(f"Kliens E2E Integrációs Teszt: {CLIENT_ID}")
    print(f"  Célpont: {HOST}:{PORT_EDGE}")
    print(f"  Körök: {ROUNDS}\n")

    clear()

    for rnd in range(1, ROUNDS + 1):
        print(f"=== {rnd}. KÖR ===")

        # 1. Adat beküldése linear_regression formátumban
        train_data = [[float(j), float(rnd * 10 + j * 0.5)] for j in range(8)]
        r = gw("/data", "post", json={"data": train_data})
        if r.status_code != 202:
            print(f"HIBA – Gateway /data: {r.status_code} {r.text}")
            sys.exit(1)
        print(f"  [1] Adat elküldve (Gateway 202)")

        # 2. Várakozás: preprocessing + training lefut
        print("  [2] Várakozás preprocessing & training-re...")
        ok = False
        for _ in range(POLL_ATTEMPTS):
            st = get_status()
            if st.get("local_weights"):
                print(f"  [2] Training kész.")
                ok = True
                break
            time.sleep(2)
        if not ok:
            print(f"  TIMEOUT – Training nem futott le. Státusz: {get_status()}")
            sys.exit(1)

        # 3. Szimulált globális modell frissítés a /model végponton át
        fake_weights = {"slope": [0.5 * rnd], "bias": 0.1 * rnd}
        r = gw("/model", "post", json={"message": "update", "weights": fake_weights, "client_id": CLIENT_ID})
        if r.status_code != 202:
            print(f"HIBA – Gateway /model: {r.status_code} {r.text}")
            sys.exit(1)
        print(f"  [3] Globális modell elküldve")

        # 4. Updater ellenőrzése
        print("  [4] Várakozás Updater-re...")
        ok = False
        for _ in range(POLL_ATTEMPTS):
            st = get_status()
            gw_raw = st.get("global_weights")
            if gw_raw:
                saved = json.loads(gw_raw) if isinstance(gw_raw, str) else gw_raw
                if saved.get("slope") == fake_weights["slope"]:
                    print(f"  [4] Updater kész. Globális modell mentve.")
                    ok = True
                    break
            time.sleep(1)
        if not ok:
            print(f"  TIMEOUT – Updater nem frissített. Státusz: {get_status()}")
            sys.exit(1)

        clear()
        print()

    print(f"SIKER! {CLIENT_ID} minden köre ({ROUNDS}) sikeresen lefutott.")
    sys.exit(0)


if __name__ == "__main__":
    run_test()
