"""Ábrák és összesítő táblázat a mérésekből, az ismétlések átlagával és szórásával.

    python3 Tests/plot.py
Bemenet: results/centralized.json és results/run_*/ mappák (ha nincs run_* mappa, a results/ mappa fájljai)
Kimenet: results/fl_accuracy.png, fl_scaling.png, problems.png, dp.png, summary.md
"""
import json
import os
import statistics
from glob import glob

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
RUN_DIRS = sorted(glob(os.path.join(RESULTS, "run_*"))) or [RESULTS]


def load(pattern):
    """Az összes ismétlés fájljai, a sikertelen (üres) futások nélkül."""
    runs = []
    for folder in RUN_DIRS:
        for path in sorted(glob(os.path.join(folder, pattern))):
            with open(path) as f:
                run = json.load(f)
            if run.get("history", True):
                runs.append(run)
    return runs


def group(runs, *keys):
    """Az azonos beállítású futások (az ismétlések) egy csoportba."""
    groups = {}
    for run in runs:
        groups.setdefault(tuple(run[k] for k in keys), []).append(run)
    return groups


def mean_std(values):
    if len(values) < 2:
        return values[0], 0.0
    return statistics.mean(values), statistics.stdev(values)


def bias(h):
    return (h["bias_x"] ** 2 + h["bias_y"] ** 2) ** 0.5


def average_time(run, rounds=None):
    history = run["history"][:rounds]
    return sum(h["time"] for h in history) / len(history)


def round_curve(runs):
    """Körönkénti átlagos ADE és szórás, csak a minden ismétlésben meglévő körökre."""
    n = min(len(run["history"]) for run in runs)
    means, stds = [], []
    for i in range(n):
        m, s = mean_std([run["history"][i]["ade"] for run in runs])
        means.append(m)
        stds.append(s)
    return list(range(1, n + 1)), means, stds


def rounds_to_reach(run, target):
    """Hányadik körben éri el (vagy múlja felül) a centralizált modell pontosságát."""
    for h in run["history"]:
        if h["ade"] <= target:
            return h["round"]
    return None


def percent(fl, central):
    # pozitív = az FL jobb (kisebb hiba / kisebb torzítás)
    return (central - fl) / central * 100


def fmt(values, digits=2):
    m, s = mean_std(values)
    return f"{m:.{digits}f} ± {s:.{digits}f}"


with open(os.path.join(RESULTS, "centralized.json")) as f:
    central = json.load(f)
c_last = central[-1]
fl_runs = load("fl_*.json")
problems_runs = load("problems_*.json")
dp_runs = load("dp_*.json")

# 1. pontosság körönként, a legkisebb kliensszámmal, a centralizált modellel együtt
if fl_runs:
    smallest = min(run["clients"] for run in fl_runs)
    fig, ax = plt.subplots(figsize=(8, 5))
    for (aggregator, local_aggs), runs in sorted(group([r for r in fl_runs if r["clients"] == smallest],
                                                       "aggregator", "local_aggs").items()):
        x, m, s = round_curve(runs)
        ax.plot(x, m, marker="o", ms=3, label=f"{aggregator}, {local_aggs} lok. agg")
        ax.fill_between(x, [a - b for a, b in zip(m, s)], [a + b for a, b in zip(m, s)], alpha=0.2)
    ax.plot([h["round"] for h in central], [h["ade"] for h in central], "k--", label="centralizált")
    ax.set_title(f"Pontosság a teszthalmazon ({smallest} kliens)")
    ax.set_xlabel("kör")
    ax.set_ylabel("ADE (pixel)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "fl_accuracy.png"), dpi=150)

# 2. skálázódás: átlagos körídő a kliensszám függvényében, aggregátoronként
if fl_runs:
    aggregators = sorted(set(run["aggregator"] for run in fl_runs))
    fig, axes = plt.subplots(1, len(aggregators), figsize=(5 * len(aggregators), 4), sharey=True, squeeze=False)
    for ax, aggregator in zip(axes[0], aggregators):
        mine = [r for r in fl_runs if r["aggregator"] == aggregator]
        for local_aggs in sorted(set(r["local_aggs"] for r in mine)):
            points = []
            for (clients,), runs in sorted(group([r for r in mine if r["local_aggs"] == local_aggs], "clients").items()):
                # csak az első 3 kör, hogy a hosszú futás összevethető legyen a 3 körösekkel
                points.append((clients, *mean_std([average_time(r, 3) for r in runs])))
            ax.errorbar([p[0] for p in points], [p[1] for p in points], yerr=[p[2] for p in points],
                        marker="o", capsize=3, label=f"{local_aggs} lok. agg")
        ax.set_xscale("log", base=2)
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
    groups = group(problems_runs, "problem", "aggregator")
    width = 0.8 / len(aggs)
    fig, ax = plt.subplots(figsize=(12, 5))
    for i, aggregator in enumerate(aggs):
        values, errors = [], []
        for problem in problems:
            runs = groups.get((problem, aggregator), [])
            m, s = mean_std([r["history"][-1]["ade"] for r in runs]) if runs else (0, 0)
            values.append(m)
            errors.append(s)
        ax.bar([p + i * width for p in range(len(problems))], values, width, yerr=errors, capsize=3, label=aggregator)
    ax.axhline(c_last["ade"], color="black", linestyle="--", label="centralizált")
    ax.set_xticks([p + 0.4 - width / 2 for p in range(len(problems))])
    ax.set_xticklabels(problems, rotation=30)
    ax.set_yscale("log")   # a támadó nagyságrendekkel rosszabb lehet
    ax.set_ylabel("ADE az utolsó körben (pixel)")
    ax.set_title(f"FL problémák ({problems_runs[0]['clients']} kliens, {problems_runs[0]['local_aggs']} lokális aggregátor)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "problems.png"), dpi=150)

# 4. differenciális adatvédelem: ADE körönként, kliensszámonként külön ábrán
if dp_runs:
    client_counts = sorted(set(run["clients"] for run in dp_runs))
    fig, axes = plt.subplots(1, len(client_counts), figsize=(6 * len(client_counts), 4), squeeze=False)
    for ax, clients in zip(axes[0], client_counts):
        for (epsilon,), runs in sorted(group([r for r in dp_runs if r["clients"] == clients], "epsilon").items()):
            x, m, s = round_curve(runs)
            label = "nincs DP" if epsilon == 0 else f"ε = {epsilon}"
            ax.plot(x, m, marker="o", ms=3, label=label)
            ax.fill_between(x, [a - b for a, b in zip(m, s)], [a + b for a, b in zip(m, s)], alpha=0.2)
        ax.plot([h["round"] for h in central], [h["ade"] for h in central], "k--", label="centralizált")
        ax.set_yscale("log")
        ax.set_title(f"Differenciális adatvédelem, {clients} kliens")
        ax.set_xlabel("kör")
        ax.set_ylabel("ADE (pixel)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(RESULTS, "dp.png"), dpi=150)

# 5. összesítő táblázat, az ismétlések átlagával és szórásával
lines = [f"Ismétlések száma: {len(RUN_DIRS)} ({', '.join(os.path.basename(d) for d in RUN_DIRS)})",
         "",
         f"Centralizált modell ({len(central)} kör): ADE {c_last['ade']:.2f}, FDE {c_last['fde']:.2f}, "
         f"|torzítás| {bias(c_last):.2f} px, körönként {sum(h['time'] for h in central) / len(central):.1f} s",
         "",
         "Minden érték az ismétlések átlaga ± szórása. A centralizált modellel mindig ugyanannyi kör után "
         "hasonlítunk, ahány körös a futás.",
         "",
         "| Futás | ism. | körök | ADE | ADE vs. centr. (%) | FDE | \\|torzítás\\| | torzítás vs. centr. (%) | "
         "átl. körídő (s) | centr. ADE elérése (kör) |",
         "|---|---|---|---|---|---|---|---|---|---|"]


def table_row(name, runs):
    n = min(len(r["history"]) for r in runs)
    c = central[min(n, len(central)) - 1]   # a centralizált ugyanennyi kör után
    last = [r["history"][n - 1] for r in runs]
    reached = [rounds_to_reach(r, c_last["ade"]) for r in runs]
    reached = [x for x in reached if x is not None]
    reach_text = f"{fmt(reached, 1)} ({len(reached)}/{len(runs)})" if reached else "-"
    return (f"| {name} | {len(runs)} | {n} | {fmt([h['ade'] for h in last])} | "
            f"{fmt([percent(h['ade'], c['ade']) for h in last], 1)} | {fmt([h['fde'] for h in last])} | "
            f"{fmt([bias(h) for h in last])} | {fmt([percent(bias(h), bias(c)) for h in last], 1)} | "
            f"{fmt([average_time(r) for r in runs], 1)} | {reach_text} |")


for (aggregator, clients, local_aggs), runs in sorted(group(fl_runs, "aggregator", "clients", "local_aggs").items()):
    lines.append(table_row(f"fl / {aggregator} / {clients} kl. / {local_aggs} lok. agg", runs))
for (problem, aggregator), runs in group(problems_runs, "problem", "aggregator").items():
    lines.append(table_row(f"{problem} / {aggregator} / {runs[0]['clients']} kl. / {runs[0]['local_aggs']} lok. agg", runs))
for (clients, epsilon), runs in sorted(group(dp_runs, "clients", "epsilon").items()):
    lines.append(table_row(f"dp ε={epsilon} / {runs[0]['aggregator']} / {clients} kl. / {runs[0]['local_aggs']} lok. agg", runs))

efficiency = []
for folder in RUN_DIRS:
    path = os.path.join(folder, "efficiency.json")
    if os.path.exists(path):
        with open(path) as f:
            efficiency.append(json.load(f))
if efficiency:
    lines += ["", f"Hatékonyság ({len(efficiency)} ismétlés): "
              f"hideg kör {fmt([e['cold_round_s'] for e in efficiency], 1)} s, "
              f"meleg kör {fmt([e['warm_round_s'] for e in efficiency], 1)} s, "
              f"nullára skálázás {fmt([e['scale_to_zero_s'] for e in efficiency], 0)} s, "
              f"memória {fmt([e['idle_memory_gib'] for e in efficiency], 1)} -> "
              f"{fmt([e['busy_memory_gib'] for e in efficiency], 1)} GiB, "
              f"inferencia átlag {fmt([e['inference_avg_ms'] for e in efficiency], 0)} ms, "
              f"p95 {fmt([e['inference_p95_ms'] for e in efficiency], 0)} ms"]

with open(os.path.join(RESULTS, "summary.md"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
