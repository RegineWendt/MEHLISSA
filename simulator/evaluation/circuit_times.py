#!/usr/bin/env python3
"""Distribution of circulation times per path, old vs BP3D model.

Reads the half-circuit logs of MEHLISSA (--flowLog P -> P_halfcircuits.csv,
one line per particle and pump-to-pump passage, times in whole seconds).
A full circulation is a systemic half (left pump -> right pump) followed by
the next pulmonary half of the same particle. Every full circulation is
attributed to the first systemic capillary bed it passed, merged to coarse
body regions that exist in both models (REGION_OLD / REGION_BP3D), and the
quantiles of the full circulation time are reported per region and model.

Expected per region (ICRP 89, central volume principle): the full circuit
through a region takes about arteries + organ + veins + lung + heart; the
calibration only fixes the flow-weighted mean over all regions (48.7 s),
so organs with much blood per flow (muscle, skin, fat) are slow and the
kidney or brain are fast. A wide distribution is expected; see the
'icrp_s' column (ICRP 89 organ time T_g = blood volume share / flow share
x 48.7 s, from icrp_times.py, plus the common rest of the circuit).

Usage: circuit_times.py OUTPREFIX NAME:DIR:MODEL [NAME:DIR:MODEL ...]
       (MODEL = configuration name, e.g. bp3d_icrp_vk or old95_icrp)
"""
import collections
import csv
import glob
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BP3D = os.path.join(HERE, "..", "..", "models", "bp3d")
sys.path.insert(0, HERE)
import compare_models as cm  # noqa: E402

REGIONS = ["head/neck", "kidneys", "liver", "spleen", "GI tract", "arms",
           "trunk wall/heart", "pelvis", "thigh/knee", "lower leg/foot"]

# old model organ segments (models/old95/95_vasculature.csv) -> region
REGION_OLD = {9: "head/neck", 40: "kidneys", 36: "liver", 30: "spleen",
              39: "GI tract", 24: "trunk wall/heart", 47: "pelvis",
              51: "pelvis", 49: "thigh/knee", 52: "thigh/knee",
              54: "thigh/knee", 56: "thigh/knee", 59: "lower leg/foot",
              60: "lower leg/foot"}
REGION_OLD.update({i: "arms" for i in (11, 15, 17, 21, 23, 27, 29, 33)})

# ICRP 89 flow groups of the BP3D model -> region
REGION_BP3D = {}
for region, groups in {
    "head/neck": ("brain", "head rest", "thyroid"),
    "kidneys": ("kidney",), "liver": ("liver arterial",),
    "spleen": ("spleen",),
    "GI tract": ("small intestine", "large intestine", "stomach",
                 "pancreas"),
    "arms": ("upper arm", "forearm", "hand"),
    "trunk wall/heart": ("thorax wall", "abdominal wall", "coronary"),
    "pelvis": ("pelvis", "gonads"),
    "thigh/knee": ("thigh/knee",), "lower leg/foot": ("lower leg", "foot"),
}.items():
    for g in groups:
        REGION_BP3D[g] = region

PUMPS = {"old95": (2, 58)}


def pumps(model):
    """Left and right heart pump IDs of a model (from its config)."""
    if model.startswith("old95"):
        return PUMPS["old95"]
    cfg = cm.config_file(os.path.join(HERE, "..", "configs"), model)
    vals = {}
    for line in open(cfg):
        line = line.split("#")[0]
        if "=" in line:
            k, v = (x.strip() for x in line.split("=", 1))
            vals[k] = v
    return int(vals["leftHeart"]), int(vals["rightHeart"])


def bed_region(model):
    """Function vessel ID -> body region of a capillary bed (None if not a bed)."""
    if model.startswith("old95"):
        return REGION_OLD.get
    groups = {int(r["id"]): r["group"] for r in csv.DictReader(
        line for line in open(os.path.join(BP3D, "flow_icrp89_groups.csv"))
        if not line.startswith("#"))}

    def region(v):
        g = groups.get(v)
        if g is None:
            return None
        base = g[:-2] if g.endswith((" L", " R")) else g
        for key, r in REGION_BP3D.items():
            if base.startswith(key):
                return r
        return None
    return region


def full_circuits(path, left, right, region):
    """Full circuits (left pump -> left pump) of a flow log as (region of the
    first capillary bed, duration in s, number of capillary beds passed)."""
    rows = list(csv.DictReader(open(path)))
    by_p = collections.defaultdict(list)
    for r in rows:
        by_p[r["particle"]].append(r)
    out = []
    for rs in by_p.values():
        rs.sort(key=lambda r: float(r["t_start"]))
        for x, y in zip(rs, rs[1:]):
            if int(x["from_pump"]) == left and int(y["to_pump"]) == left:
                out.append((region(int(x["first_kind2"])),
                            float(y["t_end"]) - float(x["t_start"]),
                            int(x["kind2_passed"])))
    return out


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def main():
    prefix = sys.argv[1]
    result = {}
    for spec in sys.argv[2:]:
        name, d, model = spec.split(":")
        left, right = pumps(model)
        region = bed_region(model)
        circ = []
        for f in sorted(glob.glob(os.path.join(d, f"{model}_s*_halfcircuits.csv"))):
            circ += full_circuits(f, left, right, region)
        allt = [t for _, t, _ in circ]
        res = {"all": {"n": len(allt), "mean": statistics.mean(allt),
                       "p5": q(allt, .05), "p25": q(allt, .25),
                       "median": q(allt, .5), "p75": q(allt, .75),
                       "p95": q(allt, .95), "max": max(allt),
                       "two_beds": sum(1 for _, _, k in circ if k > 1)
                       / len(circ)}}
        for g in REGIONS:
            ts = [t for r, t, _ in circ if r == g]
            if ts:
                res[g] = {"n": len(ts), "share": len(ts) / len(circ),
                          "mean": statistics.mean(ts), "p5": q(ts, .05),
                          "median": q(ts, .5), "p95": q(ts, .95)}
        res["_times"] = {g: [t for r, t, _ in circ if r == g] for g in REGIONS}
        res["_all"] = allt
        result[name] = res
    with open(prefix + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "region", "n", "share", "mean_s", "p5_s",
                    "median_s", "p95_s"])
        for n, res in result.items():
            for g in ["all"] + REGIONS:
                if g in res:
                    r = res[g]
                    w.writerow([n, g, r["n"], round(r.get("share", 1), 4),
                                round(r["mean"], 2), r["p5"], r["median"],
                                r["p95"]])
    json.dump({n: {k: v for k, v in r.items() if not k.startswith("_")}
               for n, r in result.items()}, open(prefix + ".json", "w"),
              indent=1)
    for n, res in result.items():
        a = res["all"]
        print(f"\n{n}: {a['n']} full circuits, mean {a['mean']:.1f} s, "
              f"P5 {a['p5']:.0f} / P25 {a['p25']:.0f} / median "
              f"{a['median']:.0f} / P75 {a['p75']:.0f} / P95 {a['p95']:.0f}"
              f" / max {a['max']:.0f} s, two beds {100*a['two_beds']:.1f} %")
        for g in REGIONS:
            if g in res:
                r = res[g]
                print(f"  {g:18s} share {100*r['share']:5.1f} %  mean "
                      f"{r['mean']:5.1f}  P5 {r['p5']:4.0f}  median "
                      f"{r['median']:4.0f}  P95 {r['p95']:4.0f}")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(result)
    colors = ["#7f8c8d", "#c0392b", "#2e6fb5"]
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.6),
                            gridspec_kw={"width_ratios": [1, 1.6]})
    for i, n in enumerate(names):
        ts = result[n]["_all"]
        bins = range(0, 181, 2)
        axs[0].hist(ts, bins=bins, histtype="step", lw=1.6,
                    color=colors[i % 3], density=True,
                    label=f"{n}: mean {result[n]['all']['mean']:.0f} s, "
                          f"median {result[n]['all']['median']:.0f} s")
    axs[0].set_xlabel("full circulation time (left heart -> left heart) [s]")
    axs[0].set_ylabel("density")
    axs[0].legend(fontsize=7, frameon=False)
    k = len(names)
    for i, n in enumerate(names):
        data = [result[n]["_times"][g] or [float("nan")] for g in REGIONS]
        pos = [j + (i - (k - 1) / 2) * 0.27 for j in range(len(REGIONS))]
        bp = axs[1].boxplot(data, positions=pos, widths=0.24, whis=(5, 95),
                            showfliers=False, patch_artist=True)
        for b in bp["boxes"]:
            b.set(facecolor=colors[i % 3], alpha=0.75, lw=0.6)
        for part in ("medians", "whiskers", "caps"):
            for x in bp[part]:
                x.set(color="#333333", lw=0.8)
    axs[1].set_xticks(range(len(REGIONS)))
    axs[1].set_xticklabels(REGIONS, rotation=35, ha="right", fontsize=8)
    axs[1].set_ylabel("full circulation time [s] (box P25-P75, "
                      "whiskers P5-P95)")
    for ax in axs:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#dddddd", lw=0.6)
    fig.suptitle("Circulation times by first capillary bed "
                 "(10 runs x 1000 particles x 1800 s; 1-s resolution)",
                 fontsize=10)
    fig.tight_layout()
    for ext in ["png", "pdf", "svg"]:
        fig.savefig(f"{prefix}.{ext}", dpi=150)


if __name__ == "__main__":
    main()
