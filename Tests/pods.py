import json
import subprocess
import time

# A három klaszterben futó Knative podok, a CPU- és memóriahasználatukkal együtt.
CLUSTERS = {
    "kliens": ["sfl-edge-worker", "sfl-edge-worker2"],
    "lokális": ["sfl-local-worker"],
    "globális": ["sfl-global-worker"],
}


def stats(node):
    r = subprocess.run(["docker", "exec", node, "crictl", "stats", "-o", "json"], capture_output=True, text=True)
    return json.loads(r.stdout)["stats"]


def measure(node):
    """Podonként az eddig elhasznált CPU idő (ns), a mérés ideje (ns) és a memória (bájt)."""
    pods = {}
    for c in stats(node):
        pod = c["attributes"]["labels"]["io.kubernetes.pod.name"]
        if "-deployment-" not in pod or not (c.get("cpu") and c.get("memory")):
            continue
        if not (c["cpu"].get("usageCoreNanoSeconds") and c["memory"].get("workingSetBytes")):
            continue   # épp induló vagy leálló konténer, még nincs adata
        p = pods.setdefault(pod, {"cpu": 0, "time": 0, "memory": 0})
        p["cpu"] += int(c["cpu"]["usageCoreNanoSeconds"]["value"])
        p["time"] = int(c["cpu"]["timestamp"])
        p["memory"] += int(c["memory"]["workingSetBytes"]["value"])
    return pods


first = {node: measure(node) for nodes in CLUSTERS.values() for node in nodes}
time.sleep(3)

print(f"{'KLASZTER':<10}{'POD':<52}{'CPU (mag)':>10}{'MEMÓRIA':>12}")
count = cpu_sum = memory_sum = 0
for cluster, nodes in CLUSTERS.items():
    rows = []
    for node in nodes:
        for pod, now in measure(node).items():
            before = first[node].get(pod)
            if before is None or now["time"] <= before["time"]:
                cpu = 0.0
            else:
                cpu = (now["cpu"] - before["cpu"]) / (now["time"] - before["time"])
            rows.append((pod, cpu, now["memory"] / 1024 ** 2))
    for pod, cpu, memory in sorted(rows):
        print(f"{cluster:<10}{pod:<52}{cpu:>10.2f}{memory:>8.0f} MiB")
        count += 1
        cpu_sum += cpu
        memory_sum += memory
total = f"összesen {count} pod"
print(f"{'':<10}{total:<52}{cpu_sum:>10.2f}{memory_sum:>8.0f} MiB")
