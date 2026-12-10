"""Charts for Phase 1, Part 2a: the preview run and follow-up Z on ibm_kingston (2026-12-10).
    python experiments/p2a_charts.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
from csea.chip import N_HELP, ROUNDS, sentinels  # noqa: E402
from p2a_explore import _pool, load_raw  # noqa: E402

RES = ROOT / "results" / "p2a"
OUT = ROOT / "charts"
OUT.mkdir(exist_ok=True)
INK, MUTED, GRID = "#1f2328", "#59636e", "#d8dee4"
BLUE, PURPLE, GREEN, GREY = "#0969da", "#8250df", "#1a7f37", "#8c959f"


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=MUTED)
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def quiet_vs_model():
    pr = json.loads((RES / "pilot_result.json").read_text(encoding="utf-8"))
    reh = json.loads((RES / "rehearsal.json").read_text(encoding="utf-8"))["background_p_quiet"]
    a = pr["analysis"]["sentinel"]
    ids = sorted(a, key=int)
    n = a[ids[0]]["shots"]
    x = np.arange(len(ids))
    chip = [a[i]["p"][0] * 100 for i in ids]
    err = [1.96 * math.sqrt(a[i]["p"][0] * (1 - a[i]["p"][0]) / n) * 100 for i in ids]
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.bar(x - 0.2, [reh[i] * 100 for i in ids], 0.38, color=GREY, label="simulated copy of the chip (IBM calibration)")
    ax.bar(x + 0.2, chip, 0.38, color=BLUE, yerr=err, ecolor=INK, capsize=2, label="ibm_kingston (preview run, 95% CI)")
    ax.axhline(15, color=MUTED, ls="--", lw=1)
    ax.text(len(ids) - 0.5, 15.3, "C2 limit 15%", color=MUTED, fontsize=8, ha="right")
    ax.set_xticks(x, [f"d{i}" for i in ids])
    ax.set_ylabel("quiet sentinel reading (%)", color=INK)
    ax.set_title("Part 2a preview - the sentinels work on the chip and match its calibration", color=INK, loc="left")
    ax.set_ylim(0, 22)
    style(ax)
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT / "p2a_quiet_vs_model.png", dpi=150)
    plt.close(fig)


def helper_state_effect():
    raw = load_raw(RES / "raw_pilot.npz")
    cats = ["never read 1", "read 1 in all\n10 rounds", "|imbalance|\n1-2 rounds", "|imbalance|\n3-5 rounds"]
    acc = {c: [] for c in cats}
    for s in ("even", "odd"):
        mid = _pool(raw, s, 4, "mid").reshape(-1, ROUNDS, N_HELP).astype(int)
        sen = _pool(raw, s, 4, "sen")
        for col, i in enumerate(sentinels(s)):
            for j in (i - 1, i):
                if not 0 <= j < N_HELP:
                    continue
                clean = np.ones(len(sen), bool)
                for k in (i - 1, i):
                    if 0 <= k < N_HELP and k != j:
                        clean &= mid[:, :, k].sum(1) == 0
                h = mid[:, :, j]
                tot, imb = h.sum(1), np.abs(h[:, :5].sum(1) - h[:, 5:].sum(1))
                f = sen[:, col]
                for c, m in zip(cats, [tot == 0, tot == 10, (imb >= 1) & (imb <= 2), imb >= 3]):
                    acc[c].append(f[m & clean])
    p, e, ns = [], [], []
    for c in cats:
        x = np.concatenate(acc[c])
        q = x.mean()
        p.append(q * 100)
        e.append(1.96 * math.sqrt(q * (1 - q) / len(x)) * 100)
        ns.append(len(x))
    fig, ax = plt.subplots(figsize=(8, 4.2))
    cols = [GREY, GREEN, PURPLE, PURPLE]
    ax.bar(range(4), p, 0.6, color=cols, yerr=e, ecolor=INK, capsize=3)
    for k in range(4):
        ax.text(k, p[k] + e[k] + 0.6, f"n = {ns[k]:,}", ha="center", fontsize=8, color=MUTED)
    ax.set_xticks(range(4), cats, fontsize=9)
    ax.set_ylabel("sentinel flips (%)", color=INK)
    ax.set_title("Lead from the preview: a helper that changes state mid-circuit disturbs its neighbour\n"
                 "(measurement-only context, all 20 sentinel-helper pairs pooled, 95% CI; exploratory)",
                 color=INK, loc="left", fontsize=10)
    ax.set_ylim(0, 22)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "p2a_helper_state_effect.png", dpi=150)
    plt.close(fig)


def zz_map():
    r = json.loads((RES / "zz_result.json").read_text(encoding="utf-8"))
    P = r["pairs"]
    lab = [f"{p['setting'][0]} d{p['data']}-h{p['helper']}" for p in P]
    z = [p["zeta_khz"] for p in P]
    ul = [p["zeta_ul95_khz"] for p in P]
    flagged = {("even", 4, 3), ("odd", 7, 6), ("even", 2, 1), ("even", 2, 2)}
    fig, ax = plt.subplots(figsize=(11, 4.2))
    x = np.arange(len(P))
    cols = [PURPLE if (p["setting"], p["data"], p["helper"]) in flagged else BLUE for p in P]
    ax.bar(x, z, 0.6, color=cols)
    ax.scatter(x, ul, marker="_", s=160, color=INK, zorder=3, label="95% upper limit")
    ax.set_xticks(x, lab, rotation=60, fontsize=8)
    ax.set_ylabel("static coupling zeta (kHz)", color=INK)
    ax.set_title("Follow-up Z - the static coupling is small on all 20 pairs (purple: the preview's 4 strongest)",
                 color=INK, loc="left")
    ax.set_ylim(0, 14)
    style(ax)
    ax.legend(fontsize=8, frameon=False, loc="upper right")
    fig.tight_layout()
    fig.savefig(OUT / "p2a_zz_map.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    quiet_vs_model()
    helper_state_effect()
    zz_map()
    print("wrote", [p.name for p in sorted(OUT.glob("p2a_*.png"))])
