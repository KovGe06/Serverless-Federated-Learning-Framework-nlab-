import time
import requests
import threading
import sys
import json

# --- KONFIGURÁCIÓ ---
NUM_LOCAL_AGGS = 2
NUM_CLIENTS_PER_LOCAL = 2
TOTAL_CLIENTS = NUM_LOCAL_AGGS * NUM_CLIENTS_PER_LOCAL

POLL_ATTEMPTS = 120
POLL_INTERVAL = 2

# Knative cold start akár 30mp is lehet, ezért 60s timeout a gateway hívásokra
GATEWAY_TIMEOUT = 60
# Hány próba az adat beküldéséhez (cold start esetén)
DATA_SEND_RETRIES = 5

CLUSTER_CONFIG = {
    "sfl-edge":   {"ip": "127.0.0.1", "port": 8082},
    "sfl-local":  {"ip": "127.0.0.1", "port": 8081},
    "sfl-global": {"ip": "127.0.0.1", "port": 8080},
}

def make_url(cluster: str, service: str) -> tuple[str, dict]:
    cfg = CLUSTER_CONFIG[cluster]
    base = f"http://{cfg['ip']}:{cfg['port']}"
    host = f"{service}.default.127.0.0.1.sslip.io"
    return base, {"Host": host}

def edge_url(client_id: str):
    """sfl-edge cluster → gateway-<client_id> ksvc"""
    return make_url("sfl-edge", f"gateway-{client_id}")

def local_agg_url(agg_idx: int):
    """sfl-local cluster → receiver-local-agg-<idx> ksvc"""
    return make_url("sfl-local", f"receiver-local-agg-{agg_idx}")

def global_agg_url():
    """sfl-global cluster → receiver-global ksvc"""
    return make_url("sfl-global", "receiver-global")

# --- EREDMÉNY GYŰJTŐ ---
results = {"success": 0, "lock": threading.Lock()}

# --- KLIENS LOGIKA ---

def test_client(client_idx: int):
    client_id = f"client-{client_idx}"
    base, headers = edge_url(client_id)

    print(f"🚀 [{client_id}] sfl-edge -> {headers['Host']}")

    try:
        # 1. Saját állapot törlése (sfl-edge) – hosszabb timeout, cold start esetén is működjön
        try:
            r = requests.delete(f"{base}/status/{client_id}", headers=headers, timeout=GATEWAY_TIMEOUT)
            if r.status_code not in (200, 204, 404):
                print(f"⚠️  [{client_id}] Takarítás válaszkód: {r.status_code}")
        except Exception as e:
            print(f"⚠️  [{client_id}] Takarítás sikertelen (folytatás): {e}")

        # 2. Adat küldése – retry cold start esetén
        sent = False
        for attempt in range(1, DATA_SEND_RETRIES + 1):
            try:
                res = requests.post(
                    f"{base}/data", json={"val": 42},
                    headers=headers, timeout=GATEWAY_TIMEOUT
                )
                if res.status_code == 202:
                    print(f"[{client_id}] Adat elküldve (#{attempt})")
                    sent = True
                    break
                print(f"⚠️  [{client_id}] Gateway {res.status_code}, retry {attempt}/{DATA_SEND_RETRIES}")
            except Exception as e:
                print(f"⚠️  [{client_id}] Gateway hiba, retry {attempt}/{DATA_SEND_RETRIES}: {e}")
            time.sleep(5)

        if not sent:
            print(f"❌ [{client_id}] Adat küldése sikertelen {DATA_SEND_RETRIES} próba után.")
            return

        # 3. Polling: megérkezett-e a globális modell az sfl-edge-re?
        for i in range(POLL_ATTEMPTS):
            try:
                status = requests.get(
                    f"{base}/status/{client_id}",
                    headers=headers, timeout=10
                ).json()
                lw = status.get("local_weights")
                gw = status.get("global_weights")
                if i % 10 == 0:
                    print(f"  [{client_id}] ~{i * POLL_INTERVAL}s | local_weights={'✓' if lw else '✗'} | global_weights={'✓' if gw else '✗'}")
                if gw:
                    print(f"✅ [{client_id}] SIKER – ~{i * POLL_INTERVAL}s")
                    with results["lock"]:
                        results["success"] += 1
                    return
            except Exception as e:
                print(f"⚠️  [{client_id}] Polling hiba ({i+1}/{POLL_ATTEMPTS}): {e}")
            time.sleep(POLL_INTERVAL)

        print(f"❌ [{client_id}] TIMEOUT – Nem érkezett globális frissítés.")

    except Exception as e:
        print(f"💥 [{client_id}] Kritikus hiba: {e}")

# --- TESZT BELÉPÉSI PONT ---

def run_test():
    print("--- SFL HIERARCHIKUS RENDSZER TESZT INDUL ---")
    for name, cfg in CLUSTER_CONFIG.items():
        print(f"  {name}: {cfg['ip']}:{cfg['port']}")
    print(f"  {NUM_LOCAL_AGGS} lokális aggregátor | {TOTAL_CLIENTS} kliens total\n")

    # sfl-global takarítása
    print("🧹 [sfl-global] Globális aggregátor ürítése...")
    try:
        base, headers = global_agg_url()
        requests.delete(f"{base}/status", headers=headers, timeout=GATEWAY_TIMEOUT)
        print("   ✓ sfl-global üres")
    except Exception as e:
        print(f"⚠️  sfl-global nem válaszolt: {e}")

    # sfl-local takarítása
    print("🧹 [sfl-local] Lokális aggregátorok ürítése...")
    for i in range(1, NUM_LOCAL_AGGS + 1):
        try:
            base, headers = local_agg_url(i)
            requests.delete(f"{base}/status", headers=headers, timeout=GATEWAY_TIMEOUT)
            print(f"   ✓ local-agg-{i} üres")
        except Exception as e:
            print(f"⚠️  local-agg-{i} nem válaszolt: {e}")

    print("⏳ Várakozás 15s (in-flight események leülepedése)...")
    time.sleep(15)

    # sfl-edge: kliensek párhuzamos indítása
    print("\n🏁 [sfl-edge] Kliensek indítása...\n")
    threads = []
    for i in range(1, TOTAL_CLIENTS + 1):
        t = threading.Thread(target=test_client, args=(i,), daemon=True)
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    print("\n" + "=" * 40)
    print(f"📊 EREDMÉNY: {results['success']}/{TOTAL_CLIENTS} SIKERES")
    print("=" * 40)

    if results["success"] == TOTAL_CLIENTS:
        print("\n🏆 A hierarchikus SFL rendszer hibátlanul működik!")
        sys.exit(0)
    else:
        print("\n❌ Teszt elbukott. Ellenőrizd a Knative logokat!")
        sys.exit(1)

if __name__ == "__main__":
    run_test()
