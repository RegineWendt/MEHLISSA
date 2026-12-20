#!/usr/bin/env python3
"""Figures of the fixed parameter protocol (PROTOCOL_icrp89.md).

Fig. A (results): circulation time, coverage and regional distribution of
the published 95-vessel model, the 95-vessel model with ICRP 89 inputs and
the BP3D model with ICRP 89 inputs.
Fig. B (checks): virtual organ transit times of the BP3D variants against
independent measurements, and the sensitivity of the main metrics.

Usage: fig_protocol.py <run-dir 1000> <run-dir 8200> <organ-check-dir> <prefix>
The run directories hold the raw flow logs of run_comparison.sh.
"""
import importlib.util
import json
import os
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "cm", os.path.join(HERE, "..", "..", "..", "simulator", "evaluation",
                       "compare_models.py"))
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)

# ICRP 89: total blood volume / cardiac output (model-generation/hemodynamics/icrp_times.py)
T_ICRP = 48.77
GREY, BLUE, RED = "#7f8c8d", "#2e6fb5", "#c0392b"
NAMES = {
    "old95": "95-vessel, published parameters",
    "old95_icrpT": "95-vessel, ICRP 89 inputs",
    "old95_monahanT": "95-vessel, Monahan organ times",
    "bp3d_icrpT_d3": "BP3D, ICRP 89 inputs (primary)",
    "bp3d_icrpT_d2": "BP3D, d² within groups",
    "bp3d_icrpT_g27": "BP3D, γ = 2.7",
    "bp3d_icrpT_a2": "BP3D, α = 2",
    "bp3d_monahanT_d3": "BP3D, Monahan organ times",
}


def load(rundir):
    """Results of all models of a run folder (circulation, coverage)."""
    import csv
    import collections
    import glob
    import re
    manifest = open(os.path.join(rundir, "manifest.txt")).read()
    duration = int(re.search(r"duration: (\d+)", manifest).group(1))
    models = sorted({r[0] for r in csv.reader(
        open(os.path.join(rundir, "runtime.csv")))})
    meta = {int(r["ID"]): r for r in csv.DictReader(
        open(os.path.join(cm.BP3D, "vessels_closed_meta.csv")))}
    out = {}
    for m in models:
        cfg = cm.read_cfg(cm.config_file(os.path.join(cm.ROOT, "configs"),
                                           m))
        net = os.path.normpath(os.path.join(cm.ROOT, "run",
                                            cfg["networkFile"]))
        lengths = cm.vessel_lengths(net)
        region = cm.region_of(m, meta)
        out[m] = [cm.analyse_run(p[:-len("_entries.csv")],
                                 int(cfg["leftHeart"]),
                                 int(cfg["rightHeart"]), lengths, region,
                                 duration)
                  for p in sorted(glob.glob(os.path.join(
                      rundir, f"{m}_s*_entries.csv")))]
    return out


def mean_curve(runs, key):
    return [100 * statistics.mean(r[key][i] for r in runs)
            for i in range(len(runs[0]["times"]))]


def fig_results(r1, r8, prefix):
    """Figure: circulation times, portal share and coverage of the main models."""
    main = [("old95", GREY), ("old95_icrpT", BLUE), ("bp3d_icrpT_d3", RED)]
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.6))
    ax = axs[0]
    for m, c in main:
        allf = [x for r in r1[m] for x in r["full"]]
        ax.hist(allf, bins=range(0, 131, 2), density=True, histtype="step",
                lw=2, color=c, label=f"{NAMES[m]}: mean "
                f"{statistics.mean(allf):.1f} s")
    ax.axvline(T_ICRP, color="black", lw=1, ls="--",
               label=f"ICRP 89 blood volume / CO = {T_ICRP:.1f} s")
    ax.set_xlabel("circulation time, left heart → left heart [s]")
    ax.set_ylabel("density")
    ax.set_title("(a) circulation time, 1000 particles", fontsize=10)
    ax.legend(fontsize=7.5, frameon=False)
    ax = axs[1]
    t = r1["old95"][0]["times"]
    for m, c in main:
        ax.plot(t, mean_curve(r1[m], "coverage_curve_length"), color=c,
                lw=2, label=f"{NAMES[m]}, 1000 particles")
    ax.plot(t, mean_curve(r8["bp3d_icrpT_d3"], "coverage_curve_length"),
            color=RED, lw=2, ls="--",
            label="BP3D, ICRP 89 inputs, 8200 particles (same density)")
    ax.set_xlabel("simulation time [s]")
    ax.set_ylabel("vessel length entered at least once [%]")
    ax.set_ylim(0, 100)
    ax.set_title("(b) coverage (mean of 10 seeds)", fontsize=10)
    ax.legend(fontsize=7.5, frameon=False, loc="lower right")
    ax = axs[2]
    w = 0.26
    for i, (m, c) in enumerate(main):
        vals = [[r["region_share"][g] for r in r1[m]] for g in cm.GROUPS]
        ax.bar([j + (i - 1) * w for j in range(len(cm.GROUPS))],
               [100 * statistics.mean(v) for v in vals], w - 0.03,
               yerr=[100 * statistics.stdev(v) for v in vals], color=c,
               label=NAMES[m])
    ax.set_xticks(range(len(cm.GROUPS)))
    ax.set_xticklabels(cm.GROUPS, rotation=20, fontsize=8)
    ax.set_ylabel("systemic half circuits by first capillary bed [%]")
    ax.set_title("(c) regional distribution", fontsize=10)
    ax.legend(fontsize=7.5, frameon=False)
    for a in axs:
        a.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Fixed parameter protocol: transport scenario, 10 seeds × "
                 "1800 s, skip fix on (--fixSkip 1)", fontsize=10)
    fig.tight_layout()
    for ext in ["png", "pdf", "svg"]:
        fig.savefig(f"{prefix}.{ext}", dpi=150)


def fig_checks(r1, r8, checkdir, prefix):
    """Figure: virtual organ transit times of the variants against measurements."""
    bp = ["bp3d_icrpT_d3", "bp3d_icrpT_d2", "bp3d_icrpT_g27",
          "bp3d_icrpT_a2", "bp3d_monahanT_d3"]
    marks = {"bp3d_icrpT_d3": ("o", RED), "bp3d_icrpT_d2": ("s", GREY),
             "bp3d_icrpT_g27": ("^", GREY), "bp3d_icrpT_a2": ("v", GREY),
             "bp3d_monahanT_d3": ("D", BLUE)}
    checks = {m: json.load(open(os.path.join(
        checkdir, f"organ_check_{m[5:]}.json"))) for m in bp}
    organs = list(checks[bp[0]])
    fig = plt.figure(figsize=(15, 4.8))
    gs = fig.add_gridspec(1, 1, left=0.09, right=0.34, bottom=0.14, top=0.86)
    gs2 = fig.add_gridspec(1, 3, left=0.50, right=0.98, bottom=0.14,
                           top=0.86, wspace=0.12)
    ax = fig.add_subplot(gs[0])
    for j, o in enumerate(organs):
        lo, hi = checks[bp[0]][o]["measured"]
        ax.add_patch(plt.Rectangle((lo, j - 0.35), hi - lo, 0.7,
                                   color="#d5d8dc", zorder=0))
        for k, m in enumerate(bp):
            c = checks[m][o]
            mk, col = marks[m]
            ax.plot(c[c["stat"]], j + (k - 2) * 0.12, mk, color=col, ms=7,
                    mec="white", mew=1,
                    label=NAMES[m] if j == 0 else None)
    ax.set_yticks(range(len(organs)))
    ax.set_yticklabels([f"{o} ({checks[bp[0]][o]['stat']})"
                        for o in organs], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("virtual indicator transit time [s]")
    ax.set_title("(a) BP3D organ transit vs. measurement range (grey)",
                 fontsize=10)
    ax.legend(fontsize=7, frameon=False, loc="lower right")
    order = ["old95", "old95_icrpT", "old95_monahanT"] + bp
    color = {m: (GREY if m == "old95" else BLUE if m.startswith("old95")
                 else RED) for m in order}
    metrics = [("full_mean", 1, "mean circulation time [s]", "(b)"),
               ("coverage_length", 100, "coverage after 1800 s [% length]",
                "(c)"),
               ("two_beds_share", 100, "systemic circuits via\nportal system [%]", "(d)")]
    for i, (key, f, label, tag) in enumerate(metrics):
        ax = fig.add_subplot(gs2[i])
        for y, m in enumerate(order):
            v = [f * r[key] for r in r1[m]]
            ax.errorbar(statistics.mean(v), y, xerr=statistics.stdev(v),
                        fmt="o", color=color[m], ms=6)
        if key == "coverage_length":
            v = [f * r[key] for r in r8["bp3d_icrpT_d3"]]
            ax.plot(statistics.mean(v), order.index("bp3d_icrpT_d3"), "o",
                    mfc="white", mec=RED, ms=8, mew=2,
                    label="primary, 8200 particles")
            ax.legend(fontsize=7, frameon=False, loc="upper left",
                      bbox_to_anchor=(0, 1.0))
        if key == "full_mean":
            ax.axvline(T_ICRP, color="black", lw=1, ls="--")
            ax.text(T_ICRP, len(order) - 0.6, " ICRP 89", fontsize=7,
                    va="bottom")
        ax.set_yticks(range(len(order)))
        if i == 0:
            ax.set_yticklabels([NAMES[m] for m in order], fontsize=7.5)
        else:
            ax.tick_params(labelleft=False)
        ax.set_ylim(len(order) - 0.4, -0.6)
        ax.set_xlabel(label, fontsize=8.5)
        ax.set_title(f"{tag} sensitivity", fontsize=10)
        ax.grid(axis="x", color="#eeeeee")
    for a in fig.axes:
        a.spines[["top", "right"]].set_visible(False)
    fig.suptitle("Independent checks and sensitivity (1000 particles, "
                 "10 seeds; error bars: SD over seeds)", fontsize=10)
    for ext in ["png", "pdf", "svg"]:
        fig.savefig(f"{prefix}.{ext}", dpi=150)


if __name__ == "__main__":
    r1, r8 = load(sys.argv[1]), load(sys.argv[2])
    fig_results(r1, r8, sys.argv[4] + "_results")
    fig_checks(r1, r8, sys.argv[3], sys.argv[4] + "_checks")
