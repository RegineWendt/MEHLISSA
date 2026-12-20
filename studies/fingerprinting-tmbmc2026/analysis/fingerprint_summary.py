#!/usr/bin/env python3
"""Summary and figures of the fingerprinting runs (run_fingerprinting.sh).

Per run: first tile release per tissue (localization time), first arrival
of a loaded nanocollector of that tissue at the wrist (capture time; the
readout vessels of the run's event log) and locators still loaded after
1, 2, 3, 5 h. Figures show median and min-max over seeds next to the
single-run values of Wendt et al., TMBMC 2026, Table V.

Usage: fingerprint_summary.py LOGDIR OUTDIR
"""
import glob
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

TISSUES = ["esophagus", "heart", "intestine", "kidney", "liver", "lung",
           "pituitary", "stomach", "bladder"]
LABELS = ["esophagus\n(chest)", "heart", "intestine", "kidney", "liver",
          "lung", "pituitary\n(head)", "stomach\n(spleen*)",
          "bladder\n(pelvis)"]
# order of the lines in all fingerprint files (as 95_fingerprints.csv)
FILE_ORDER = ["pituitary", "esophagus", "stomach", "liver", "intestine",
              "kidney", "bladder", "heart", "lung"]
MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                      "..", "..", "models")
FILES = {"old": os.path.join(MODELS, "old95", "95_fingerprints.csv"),
         "B": os.path.join(MODELS, "bp3d", "bp3d_fingerprints.csv"),
         "BC": os.path.join(MODELS, "bp3d",
                            "bp3d_fingerprints_heartchambers.csv")}
# wrist readout: vessel 33 'Left hand' (old), left hand capillary beds (BP3D)
WRIST_OLD = {33}
WRIST_BP3D = {int(i) for i in open(os.path.join(
    MODELS, "bp3d", "bp3d_readout_wrist_left.txt")).read().split(",")}
# TMBMC 2026 Table V (one run each)
PAPER = {"loc": [40, 24, 41, 40, 40, 25, 41, 39, 46],
         "cap1000": [559, 90, 231, 240, 489, 209, 351, 250, 944],
         "cap10000": [223, 91, 152, 177, 182, 91, 158, 220, 245]}
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac",
          "#008a17", "#6a4ce2"]


def organ_ids(path):
    """First ID of each line of a fingerprint file, in file order."""
    ids = []
    for line in open(path):
        f = [x for x in line.split(",") if x.strip()]
        if f:
            ids.append(int(f[0]))
    return ids


def summarize(logdir):
    ids = {k: dict(zip(FILE_ORDER, organ_ids(f))) for k, f in FILES.items()}
    rows = []
    for f in sorted(glob.glob(os.path.join(logdir, "*_c*_s*.csv"))):
        m = re.match(r"(\w+?)_c(\d+)_s(\d+)\.csv$", os.path.basename(f))
        v, c, s = m.group(1), int(m.group(2)), int(m.group(3))
        d = pd.read_csv(f)
        tissue_id = ids[v] if v in ("B", "BC") else ids["old"]
        rel = d[d.event == "release"]
        wrist = WRIST_BP3D if v.startswith("B") else WRIST_OLD
        arr = d[(d.event == "arrive") & d.vessel.isin(wrist)]
        row = dict(variant=v, collectors=c, seed=s)
        for t in TISSUES:
            o = tissue_id[t]
            row["loc_" + t] = rel[rel.organ == o].time_s.min()
            row["cap_" + t] = arr[arr.organ == o].time_s.min()
        for h in (1, 2, 3, 5):
            row[f"loaded_{h}h"] = 1000 - int((rel.time_s <= h * 3600).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def figure(r, variants, labels, out, title, rows, logy=False):
    fig, axs = plt.subplots(len(rows), 1, figsize=(9, 2.6 * len(rows)),
                            dpi=200, sharex=True)
    axs = np.atleast_1d(axs)
    x = np.arange(len(TISSUES))
    w = 0.8 / (len(variants) + 1)
    for ax, (key, c, ylabel) in zip(axs, rows):
        pk = "loc" if key == "loc" else f"cap{c}"
        ax.scatter(x - 0.4 + w / 2, PAPER[pk], marker="D", s=22,
                   color="#191919", zorder=3, label="Paper (1 run)")
        for k, (v, lab) in enumerate(zip(variants, labels)):
            s = r[(r.variant == v) & (r.collectors == c)]
            if s.empty:
                continue
            vals = np.array([s[f"{key}_{t}"].values for t in TISSUES], float)
            xs = x - 0.4 + w * (k + 1.5)
            ax.vlines(xs, np.nanmin(vals, 1), np.nanmax(vals, 1),
                      color=COLORS[k], lw=1.2)
            ax.scatter(xs, np.nanmedian(vals, 1), s=16, color=COLORS[k],
                       edgecolor="white", linewidth=0.6, zorder=3,
                       label=f"{lab} (median, min-max of {len(s)} seeds)")
            for xi, n, hi in zip(xs, np.isnan(vals).sum(1),
                                 np.nanmax(vals, 1)):
                if n:
                    ax.text(xi, hi, f"{n}×–", fontsize=5, ha="center",
                            va="bottom", color="#666666")
        ax.set_ylabel(ylabel, fontsize=8)
        ax.tick_params(labelsize=8)
        if logy:
            ax.set_yscale("log")
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axs[-1].set_xticks(x, LABELS, fontsize=8)
    axs[0].legend(fontsize=6.5, frameon=False, ncol=2, loc="upper left",
                  bbox_to_anchor=(0, 1.45))
    fig.text(0.01, 0.003, "Old model organ in brackets; *vessel 30 of the "
             "old model is the spleen. 'n×–': n seeds without any event in "
             "the simulated time.", fontsize=6, color="#666666")
    fig.suptitle(title, fontsize=9, y=0.995)
    fig.tight_layout()
    fig.savefig(out)


def main():
    logdir, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    r = summarize(logdir)
    r.to_csv(os.path.join(outdir, "fingerprint_runs.csv"), index=False)
    med = r.groupby(["variant", "collectors"]).median(numeric_only=True)
    med.drop(columns="seed").round(1).to_csv(
        os.path.join(outdir, "fingerprint_medians.csv"))
    rows3 = (("loc", 1000, "First localization (s)"),
             ("cap", 1000, "Capture at wrist (s), 1000 NC"),
             ("cap", 10000, "Capture at wrist (s), 10 000 NC"))
    figure(r, ["P", "S", "P9", "PSt", "N", "NF"],
           ["ns-3 behaviour (as in paper)", "ns-3 + skip bug of early 2.0",
            "ns-3 + vessel-9 fix", "ns-3 + random stream after Kind-2",
            "all fixes up to 18.12.", "all fixes + pass-through check"],
           os.path.join(outdir, "fig_old95_bugfixes.png"),
           "Old 95-vessel model, 1000 locators, injection vessel 64, "
           "wrist = vessel 33", rows3)
    figure(r, ["NFT", "OIT", "B", "BC"],
           ["Old model, BVS times", "Old model, ICRP-89 protocol",
            "BP3D, ICRP-89, heart = coronary beds",
            "BP3D, ICRP-89, heart = chambers"],
           os.path.join(outdir, "fig_old95_vs_bp3d.png"),
           "Old vs. BP3D model, all fixes, tissues as in Table IV, "
           "1000 locators, left arm vein, wrist (log scale)", rows3,
           logy=True)
    print(med.round(0).to_string())


if __name__ == "__main__":
    main()
