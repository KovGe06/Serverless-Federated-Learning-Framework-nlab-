#!/usr/bin/env python3
import argparse
import json
import os
import sys
from datetime import datetime
from glob import glob

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    import numpy as np
except ImportError:
    print("Hiányzó csomag: pip install matplotlib numpy")
    sys.exit(1)

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def load_results(model):
    scale_results = {}
    model_results = {}
    for path in sorted(glob(os.path.join(RESULTS_DIR, "*.json"))):
        try:
            with open(path) as f:
                d = json.load(f)
            if d.get("model") != model:
                continue
            if d.get("type") == "scale":
                key = (d["n_clients"], d["n_local_aggs"], d.get("aggregator") or "?")
                if key not in scale_results or d["timestamp"] > scale_results[key]["timestamp"]:
                    scale_results[key] = d
            elif d.get("type") == "model" and "scenario" not in d and d.get("history") and "test_ade" in d["history"][-1]:
                model_results[d["aggregator"]] = d
        except Exception as e:
            print(f"  [warn] {os.path.basename(path)}: {e}")
    return list(scale_results.values()), list(model_results.values())


def plot(scale_results, model_results, out_path):
    has_scale = len(scale_results) > 0
    has_model = len(model_results) > 0

    if not has_scale and not has_model:
        print("Nincs adat a results/ mappában.")
        sys.exit(1)

    client_scales = sorted(set(r["n_clients"] for r in scale_results))
    row_keys      = sorted(set((r["n_local_aggs"], _agg_name(r)) for r in scale_results))
    aggregators   = sorted(set(_agg_name(r) for r in scale_results))
    agg_counts    = sorted(set(r["n_local_aggs"] for r in scale_results))

    n_rows = (2 if has_scale else 0) + (1 if has_model else 0)
    n_cols = 3 if has_scale else 2

    fig = plt.figure(figsize=(6 * n_cols, 5 * n_rows))
    fig.suptitle(
        f"Serverless Federated Learning Benchmark\n"
        f"{len(scale_results)} scale futás  |  {len(model_results)} aggregátor  |  "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        fontsize=13, fontweight="bold",
    )
    gs = gridspec.GridSpec(n_rows, n_cols, hspace=0.5, wspace=0.4)

    row = 0

    # heatmap sor 
    if has_scale:
        metrics = [
            ("avg_latency_s", "Avg E2E Latency (s)",   "YlOrRd"),
            ("straggler_s",   "Straggler (s)",          "OrRd"),
            ("success_rate",  "Success Rate",           "RdYlGn"),
        ]
        for col, (attr, title, cmap) in enumerate(metrics):
            ax = fig.add_subplot(gs[row, col])
            _heatmap(ax, scale_results, client_scales, row_keys, attr, title, cmap)
        row += 1

        ax = fig.add_subplot(gs[row, 0])
        _heatmap(ax, scale_results, client_scales, row_keys,
                 "throughput_rps", "Throughput (kliensek/s)", "YlGn")

        colors = dict(zip(aggregators, plt.cm.tab10(np.linspace(0, 0.8, max(len(aggregators), 1)))))
        styles = ["-", "--", ":", "-."]
        for col, (attr, title) in [(1, ("avg_latency_s", "Avg E2E Latency (s)")),
                                   (2, ("straggler_s",   "Straggler (s)"))]:
            ax = fig.add_subplot(gs[row, col])
            for i, agg_cnt in enumerate(agg_counts):
                for agg in aggregators:
                    pts = sorted((r["n_clients"], r[attr]) for r in scale_results
                                 if r["n_local_aggs"] == agg_cnt and _agg_name(r) == agg)
                    if pts:
                        xs, ys = zip(*pts)
                        ax.plot(xs, ys, "o", linestyle=styles[i % len(styles)], color=colors[agg],
                                label=f"{agg}, {agg_cnt} agg", lw=1.6, ms=4)
            ax.set_xlabel("Kliensek száma"); ax.set_ylabel(title)
            ax.set_title(f"{title.split(' (')[0]} vs Kliensek")
            ax.legend(fontsize=7); ax.grid(True, alpha=0.3)

        row += 1

    # Model comparison sor
    if has_model:
        ax_mse = fig.add_subplot(gs[row, 0])
        ax_lat = fig.add_subplot(gs[row, 1])
        if n_cols > 2:
            ax_div = fig.add_subplot(gs[row, 2])
        else:
            ax_div = None

        colors = plt.cm.tab10(np.linspace(0, 0.8, max(len(model_results), 1)))
        for mr, col in zip(model_results, colors):
            rounds = [r["round"] for r in mr["history"]]
            losses = [r["test_ade"] for r in mr["history"]]
            lats   = [r["avg_lat"]  for r in mr["history"]]
            divs   = [r["divergence"] for r in mr["history"]]
            label  = mr["aggregator"]

            ax_mse.plot(rounds, losses, "o-", color=col, label=label, ms=4, lw=1.5)
            ax_lat.plot(rounds, lats,   "o-", color=col, label=label, ms=4, lw=1.5)
            if ax_div:
                ax_div.plot(rounds, divs, "o-", color=col, label=label, ms=4, lw=1.5)

        baseline_path = os.path.join(RESULTS_DIR, "baselines.json")
        if os.path.exists(baseline_path):
            with open(baseline_path) as f:
                baselines = json.load(f)
            n_rounds = len(model_results[0]["history"])
            n_clients = model_results[0]["n_clients"]
            for key, name in [("centralized", "centralizált (nem FL)"),
                              (f"local_only_{n_clients}", f"csak lokális, {n_clients} kliens (nem FL)")]:
                if key in baselines:
                    hist = baselines[key][:n_rounds]
                    ax_mse.plot([h["round"] for h in hist], [h["test_ade"] for h in hist],
                                "--", color="gray" if key == "centralized" else "black", label=name, lw=1.2)
            ax_mse.axhline(baselines["constant_velocity"]["test_ade"], color="gray", linestyle=":",
                           label="állandó sebesség (nem FL)")

        ax_mse.set_title("Pontosság a tesztadaton"); ax_mse.set_xlabel("Kör")
        ax_mse.set_ylabel("Teszt ADE (px)"); ax_mse.legend(fontsize=8); ax_mse.grid(True, alpha=0.3)

        ax_lat.set_title("E2E Latency"); ax_lat.set_xlabel("Kör")
        ax_lat.set_ylabel("Latency (s)"); ax_lat.legend(fontsize=8); ax_lat.grid(True, alpha=0.3)

        if ax_div:
            ax_div.set_title("Kliens Divergencia"); ax_div.set_xlabel("Kör")
            ax_div.set_ylabel("Divergencia"); ax_div.legend(fontsize=8); ax_div.grid(True, alpha=0.3)

    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close()
    print(f"Plot mentve: {out_path}")


def _agg_name(r):
    return r.get("aggregator") or "?"


def _heatmap(ax, scale_results, client_scales, row_keys, attr, title, cmap):
    data = np.full((len(row_keys), len(client_scales)), np.nan)
    for r in scale_results:
        ri = row_keys.index((r["n_local_aggs"], _agg_name(r)))
        ci = client_scales.index(r["n_clients"])
        data[ri, ci] = r.get(attr, np.nan)

    vmin = np.nanmin(data) if not np.all(np.isnan(data)) else 0
    vmax = np.nanmax(data) if not np.all(np.isnan(data)) else 1
    im = ax.imshow(data, cmap=cmap, aspect="auto", vmin=vmin, vmax=vmax)
    ax.set_xticks(range(len(client_scales))); ax.set_xticklabels(client_scales, fontsize=8)
    ax.set_yticks(range(len(row_keys)))
    ax.set_yticklabels([f"{n} agg, {a}" for n, a in row_keys], fontsize=7)
    ax.set_xlabel("Kliensek"); ax.set_title(title)
    plt.colorbar(im, ax=ax, shrink=0.75)
    for ri in range(len(row_keys)):
        for ci in range(len(client_scales)):
            v = data[ri, ci]
            if not np.isnan(v):
                ax.text(ci, ri, f"{v:.2f}", ha="center", va="center",
                        fontsize=7, color="black")


def main():
    p = argparse.ArgumentParser(description="SFL ALLINONE plot generátor")
    p.add_argument("--out", type=str, default=None, help="Kimeneti PNG fájl")
    p.add_argument("--model", type=str, default="GRUfl", help="Csak ennek a modellnek az eredményei")
    args = p.parse_args()

    print(f"Betöltés: {RESULTS_DIR}")
    scale_results, model_results = load_results(args.model)
    print(f"  {len(scale_results)} scale eredmény, {len(model_results)} model eredmény")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = args.out or os.path.join(RESULTS_DIR, f"plot_{ts}.png")
    plot(scale_results, model_results, out_path)


if __name__ == "__main__":
    main()
