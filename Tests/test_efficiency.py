import statistics
import subprocess
import time

import requests

from common import EDGE, GATEWAY, TRAINING_HOST, setup, run_round, load_test, save
from sfl_framework.trajectories import OBS_LEN

CLIENTS = 8
LOCAL_AGGS = 2
REQUESTS = 2000   # a 0,1%-os hibaarányhoz legalább 1000 kérés kell
EDGE_SERVICES = ["gateway", "preprocessing", "training", "updater-client", "fedbary"]


def edge_pods():
    r = subprocess.run(["kubectl", f"--context={EDGE}", "get", "pods", "--no-headers"],
                       capture_output=True, text=True)
    count = 0
    for line in r.stdout.splitlines():
        name = line.split()[0]
        for service in EDGE_SERVICES:
            if name.startswith(service + "-") and "-deployment-" in name:
                count += 1
    return count


def memory_gib():
    #A kind node konténerek összes memóriahasználata.
    names = subprocess.run(["docker", "ps", "--filter", "name=sfl-", "--format", "{{.Names}}"],
                           capture_output=True, text=True).stdout.split()
    r = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}"] + names,
                       capture_output=True, text=True)
    total = 0.0
    for line in r.stdout.splitlines():
        used = line.split("/")[0].strip()
        if used.endswith("GiB"):
            total += float(used[:-3])
        elif used.endswith("MiB"):
            total += float(used[:-3]) / 1024
    return total


def wait_for_zero():
    start = time.time()
    while edge_pods() > 0 and time.time() - start < 600:
        time.sleep(5)
    return time.time() - start


setup("fed_avg", CLIENTS, LOCAL_AGGS)

print("várakozás, hogy a kliens oldali podok nullára skálázódjanak")
wait_for_zero()
idle_memory = memory_gib()
cold = run_round(CLIENTS, LOCAL_AGGS)
warm = run_round(CLIENTS, LOCAL_AGGS)
busy_memory = memory_gib()
print(f"hideg kör: {cold:.1f} s   meleg kör: {warm:.1f} s")
print(f"memória: üresjáratban {idle_memory:.1f} GiB, a körök után {busy_memory:.1f} GiB")

print("inferencia ...")
samples = load_test()
step = len(samples) // REQUESTS
times = []
failed = 0
for sample in samples[::step][:REQUESTS]:
    start = time.time()
    try:
        r = requests.post(f"{GATEWAY}/predict", json={"observed": sample[:2 * OBS_LEN]},
                          headers=TRAINING_HOST, timeout=120)
        ok = r.status_code == 200
    except requests.RequestException:
        ok = False
    if ok:
        times.append((time.time() - start) * 1000)
    else:
        failed += 1
times.sort()
sent = len(times) + failed
print(f"inferencia: átlag {statistics.mean(times):.0f} ms, p95 {times[int(len(times) * 0.95) - 1]:.0f} ms, "
      f"150 ms alatt: {sum(t < 150 for t in times)}/{len(times)}, sikertelen: {failed}/{sent}")

print("várakozás a nullára skálázásra ...")
to_zero = wait_for_zero()
print(f"nullára skálázás: {to_zero:.0f} s")

save("efficiency.json", {
    "clients": CLIENTS, "local_aggs": LOCAL_AGGS,
    "cold_round_s": cold, "warm_round_s": warm, "scale_to_zero_s": to_zero,
    "idle_memory_gib": idle_memory, "busy_memory_gib": busy_memory,
    "inference_avg_ms": statistics.mean(times), "inference_p95_ms": times[int(len(times) * 0.95) - 1],
    "inference_failed": failed, "inference_sent": sent,
    "inference_ms": times,
})
