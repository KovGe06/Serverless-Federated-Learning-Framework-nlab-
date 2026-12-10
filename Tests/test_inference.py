import statistics
import subprocess
import time

import requests

from common import EDGE, GATEWAY, TRAINING_HOST, load_test, save
from sfl_framework.trajectories import OBS_LEN

# A becslés válaszideje hidegen (a tanítás szolgáltatásból nem fut példány) és melegen.
REQUESTS = 5


def training_pods():
    r = subprocess.run(["kubectl", f"--context={EDGE}", "get", "pods", "-l", "serving.knative.dev/service=training",
                        "--no-headers"], capture_output=True, text=True, check=True)
    return len(r.stdout.splitlines())


def predict(sample):
    start = time.time()
    r = requests.post(f"{GATEWAY}/predict", json={"observed": sample[:2 * OBS_LEN]},
                      headers=TRAINING_HOST, timeout=120)
    r.raise_for_status()
    return time.time() - start


samples = load_test()[:REQUESTS]

cold = []
for sample in samples:
    while training_pods() > 0:
        time.sleep(2)
    cold.append(predict(sample))
    print(f"hideg: {cold[-1]:.2f} s", flush=True)

warm = []
for sample in samples:
    warm.append(predict(sample))
    print(f"meleg: {warm[-1] * 1000:.0f} ms", flush=True)

print(f"átlag: hideg {statistics.mean(cold):.2f} s, meleg {statistics.mean(warm) * 1000:.0f} ms")
save("inference.json", {"cold_s": cold, "warm_s": warm})
