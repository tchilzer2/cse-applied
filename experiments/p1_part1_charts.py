"""Charts for Phase 1, Part 1 (from results/p1_part1/results.json)."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
R = json.loads((ROOT / "results" / "p1_part1" / "results.json").read_text(encoding="utf-8"))
OUT = ROOT / "charts"
OUT.mkdir(exist_ok=True)

INK, MUTED, GRID = "#1f2328", "#59636e", "#d8dee4"
COL = {"B0": "#8c959f", "B1": "#bf8700", "P": "#0969da", "S": "#1a7f37", "O": "#1f2328", "D_PT": "#8250df"}
LABEL = {"B0": "B0 calibration only", "B1": "B1 sublayers separately", "P": "P sentinel probe (11)",
         "S": "S syndrome statistics", "O": "O true model", "D_PT": "probe rates at true times (diagnostic)"}


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=MUTED)
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def per_device():
    devs = R["d5"]
    keys = ["B0", "B1", "P", "S", "D_PT", "O"]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    x = np.arange(len(devs))
    w = 0.13
    for i, k in enumerate(keys):
        ax.bar(x + (i - 2.5) * w, [d["ler"][k] * 100 for d in devs], w, color=COL[k], label=LABEL[k])
    ax.set_xticks(x, [f"device {d['seed']}" for d in devs], rotation=0, fontsize=8)
    ax.set_ylabel("logical error rate (%)", color=INK)
    ax.set_title("Phase 1 Part 1 - distance-5 surface code, 10 simulated devices with crosstalk", color=INK, loc="left")
    style(ax)
    ax.legend(ncol=3, fontsize=8, frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "p1_part1_logical_error_by_device.png", dpi=160)


def gap():
    devs = R["d5"]
    rows = [("P sentinel probe", "gap_closure_P", COL["P"]), ("S syndrome statistics", "gap_closure_S", COL["S"]),
            ("probe at true times (diagnostic)", "gap_closure_D_PT", COL["D_PT"]),
            ("true rates at guessed time (diagnostic)", "gap_closure_D_OG", COL["B1"])]
    fig, ax = plt.subplots(figsize=(8.5, 3.6))
    for i, (lab, key, c) in enumerate(rows):
        v = [d[key] for d in devs if d.get(key) is not None]
        ax.scatter(v, [i] * len(v), color=c, alpha=0.55, s=28)
        ax.scatter([np.median(v)], [i], color=c, marker="|", s=600, lw=3)
    ax.axvline(0, color=MUTED, lw=1); ax.axvline(1, color=MUTED, lw=1, ls="--")
    ax.axvline(0.75, color="#cf222e", lw=1, ls=":")
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.set_xlabel("share of the B0 -> true-model gap closed (0 = no better than B0, 1 = as good as the true model)",
                  color=INK, fontsize=8)
    ax.set_title("Share of the possible improvement recovered (dots: devices, bar: median,\n"
                 "red dotted line: the 75% predicted for P in A8)", color=INK, loc="left", fontsize=10)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(colors=MUTED)
    ax.invert_yaxis()
    fig.tight_layout()
    fig.savefig(OUT / "p1_part1_gap_closed.png", dpi=160)


if __name__ == "__main__":
    per_device()
    gap()
    print("charts written to", OUT)
