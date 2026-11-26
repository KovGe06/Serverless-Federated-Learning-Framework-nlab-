"""Ábrák és összesítő táblázat a results/ mappa JSON fájljaiból, a centralizált modellel összevetve.

    python3 Tests/plot.py
Kimenet: results/fl_accuracy.png, results/fl_scaling.png, results/problems.png, results/summary.md
"""
import json
import os
from glob import glob

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def load(pattern):
    runs = []
    for path in sorted(glob(os.path.join(RESULTS, pattern))):
        with open(path) as f:
            runs.append(json.load(f))
    return [run for run in runs if run["history"]]


def bias(h):
    return (h["bias_x"] ** 2 + h["bias_y"] ** 2) ** 0.5


def average_time(run, rounds=None):
    history = run["history"][:rounds]
    return sum(h["time"] for h in history) / len(history)


def rounds_to_reach(run, target):
    """Hányadik körben éri el (vagy múlja felül) a centralizált modell pontosságát."""
    for h in run["history"]:
        if h["ade"] <= target:
            return h["round"]
    return "-"


def percent(fl, central):
    # pozitív = az FL jobb (kisebb hiba / kisebb torzítás)
    return (central - fl) / central * 100


with open(os.path.join(RESULTS, "centralized.json")) as f:
    central = json.load(f)
fl_runs = load("fl_*.json")
problems_runs = load("problems_*.json")
c_last = central[-1]

# 1. pontosság körönként, a legkisebb kliensszámmal, a centralizált modellel együtt
fig, ax = plt.subplots(figsize=(8, 5))
smallest = min(run["clients"] for run in fl_runs)
for run in fl_runs:
    if run["clients"] == smallest:
        ax.plot([h["round"] for h in run["history"]], [h["ade"] for h in run["history"]], marker="o",
                label=f"{run['aggregator']}, {run['local_aggs']} lok. agg")
ax.plot([h["round"] for h in central], [h["ade"] for h in central], "k--", label="centralizált")
ax.set_title(f"Pontosság a teszthalmazon ({smallest} kliens)")
ax.set_xlabel("kör")
ax.set_ylabel("ADE (pixel)")
ax.grid(alpha=0.3)
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(RESULTS, "fl_accuracy.png"), dpi=150)

# 2. skálázódás: átlagos körídő a kliensszám függvényében, aggregátoronként
aggregators = sorted(set(run["aggregator"] for run in fl_runs))
fig, axes = plt.subplots(1, len(aggregators), figsize=(5 * len(aggregators), 4), sharey=True, squeeze=False)
for ax, aggregator in zip(axes[0], aggregators):
    for local_aggs in sorted(set(run["local_aggs"] for run in fl_runs)):
        # csak az első 3 kör, hogy a 30 körös futás összevethető legyen a 3 körösekkel
        points = sorted((run["clients"], average_time(run, 3)) for run in fl_runs
                        if run["aggregator"] == aggregator and run["local_aggs"] == local_aggs)
        ax.plot([p[0] for p in points], [p[1] for p in points], marker="o", label=f"{local_aggs} lok. agg")
    ax.set_title(aggregator)
    ax.set_xlabel("kliensek száma")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
axes[0][0].set_ylabel("átlagos körídő (s)")
fig.tight_layout()
fig.savefig(os.path.join(RESULTS, "fl_scaling.png"), dpi=150)

# 3. FL problémák: utolsó kör ADE-je problémánként és aggregátoronként
if problems_runs:
    problems = list(dict.fromkeys(run["problem"] for run in problems_runs))
    aggs = sorted(set(run["aggregator"] for run in problems_runs))
    width = 0.8 / len(aggs)
    fig, ax = plt.subplots(figsize=(12, 5))
    for i, aggregator in enumerate(aggs):
        values = []
        for problem in problems:
            value = 0
            for run in problems_runs:
                if run["problem"] == problem and run["aggregator"] == aggregator:
                    value = run["history"][-1]["ade"]
            values.append(value)
        ax.bar([p + i * width for p in range(len(problems))], values, width, label=aggregator)
    ax.axhline(c_last["ade"], color="black", linestyle="--", label="centralizált")
    ax.set_xticks([p + 0.4 - width / 2 for p in range(len(problems))])
    ax.set_xticklabels(problems, rotation=30)
    ax.set_yscale("log")   # a támadó és a DP nagyságrendekkel rosszabb lehet
    ax.set_ylabel("ADE az utolsó körben (pixel)")
    ax.set_title("FL problémák (6 kliens, 2 lokális aggregátor)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "problems.png"), dpi=150)

# 4. összesítő táblázat
lines = [f"Centralizált modell ({len(central)} kör): ADE {c_last['ade']:.2f}, FDE {c_last['fde']:.2f}, "
         f"|torzítás| {bias(c_last):.2f} px, körönként {sum(h['time'] for h in central) / len(central):.1f} s",
         "",
         "A centralizált modellel mindig ugyanannyi kör után hasonlítunk, ahány körös a futás.",
         "",
         "| Futás | körök | ADE | ADE vs. centr. | FDE | \\|torzítás\\| | torzítás vs. centr. | átl. körídő (s) | centr. ADE elérése (kör) |",
         "|---|---|---|---|---|---|---|---|---|"]
for run in fl_runs + problems_runs:
    last = run["history"][-1]
    c = central[min(len(run["history"]), len(central)) - 1]   # a centralizált ugyanennyi kör után
    name = f"{run.get('problem', 'fl')} / {run['aggregator']} / {run['clients']} kl. / {run['local_aggs']} lok. agg"
    lines.append(f"| {name} | {len(run['history'])} | {last['ade']:.2f} | {percent(last['ade'], c['ade']):+.1f}% | "
                 f"{last['fde']:.2f} | {bias(last):.2f} | {percent(bias(last), bias(c)):+.1f}% | "
                 f"{average_time(run):.1f} | {rounds_to_reach(run, c_last['ade'])} |")

efficiency = os.path.join(RESULTS, "efficiency.json")
if os.path.exists(efficiency):
    with open(efficiency) as f:
        e = json.load(f)
    lines += ["", f"Hideg kör {e['cold_round_s']:.1f} s, meleg kör {e['warm_round_s']:.1f} s, "
              f"nullára skálázás {e['scale_to_zero_s']:.0f} s, memória {e['idle_memory_gib']:.1f} -> "
              f"{e['busy_memory_gib']:.1f} GiB, inferencia átlag {e['inference_avg_ms']:.0f} ms "
              f"(p95 {e['inference_p95_ms']:.0f} ms)"]

with open(os.path.join(RESULTS, "summary.md"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
