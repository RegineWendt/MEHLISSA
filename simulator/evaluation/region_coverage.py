#!/usr/bin/env python3
"""Coverage of the old and the BP3D model on the same coarse grid.

The old model has 95 straight segments, the BP3D model 5636. "Share of the
vessel length entered" therefore compares a coarse with a fine grid. This
tool maps every vessel of both models to the same 13 body regions and
reports per region and run:
  - first arrival: first entry into any vessel of the region (s)
  - t50 / t90: time until 50 / 90 % of the region's vessel length was
    entered (s; empty if not reached)
  - coverage: share of the region's vessel length entered at the end

Region of a vessel
  old model:  by its name (table in OLD_REGIONS, one line per segment)
  BP3D:       by where its blood goes (arteries) or comes from (veins),
              computed with the transition probabilities of the run's
              config: share of the flow through the vessel that reaches /
              left a capillary bed of each ICRP 89 flow group, groups
              merged to the coarse regions (COARSE). A vessel belongs to a
              region if >= 50 % of its flow does, otherwise to "central"
              (aorta, venae cavae, common iliac vessels, ...). Pulmonary
              vessels and lung transitions are "lung", the heart "central".

Usage: region_coverage.py <rundir> [models...]   (needs *_entries.csv from
       --flowLog runs, e.g. studies/*/analysis/run_comparison.sh)
"""
import collections
import csv
import glob
import json
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
BP3D = os.path.join(ROOT, "..", "models", "bp3d")
sys.path.insert(0, os.path.join(ROOT, "..", "model-generation", "hemodynamics"))
import make_transitions as mt  # noqa: E402
sys.path.insert(0, HERE)
import compare_models as cm  # noqa: E402

REGIONS = ["head/neck", "arm R", "arm L", "trunk wall/heart", "lung",
           "liver", "spleen", "GI tract", "kidneys", "pelvis",
           "leg R", "leg L", "central"]

LABELS = {"old95": "old model, published parameters",
          "old95_icrp": "old model (95 segments), ICRP parameters",
          "bp3d_icrp_vk": "BP3D model (5636 segments), ICRP parameters"}

# ICRP 89 flow groups (make_flow_groups.py) -> coarse region
COARSE = {
    "brain L": "head/neck", "brain R": "head/neck",
    "head rest L": "head/neck", "head rest R": "head/neck",
    "thyroid L": "head/neck", "thyroid R": "head/neck",
    "upper arm R": "arm R", "forearm R": "arm R", "hand R": "arm R",
    "upper arm L": "arm L", "forearm L": "arm L", "hand L": "arm L",
    "thorax wall L": "trunk wall/heart", "thorax wall R": "trunk wall/heart",
    "abdominal wall L": "trunk wall/heart",
    "abdominal wall R": "trunk wall/heart", "coronary": "trunk wall/heart",
    "liver arterial": "liver", "liver": "liver", "spleen": "spleen",
    "small intestine": "GI tract", "large intestine": "GI tract",
    "stomach/oesophagus": "GI tract", "pancreas": "GI tract",
    "kidney L": "kidneys", "kidney R": "kidneys",
    "pelvis L": "pelvis", "pelvis R": "pelvis", "gonads/bladder": "pelvis",
    "thigh/knee R": "leg R", "lower leg R": "leg R", "foot R": "leg R",
    "thigh/knee L": "leg L", "lower leg L": "leg L", "foot L": "leg L",
    "lung": "lung",
}

# old model (models/old95/95_vasculature.csv, names in 95_names.csv):
# organ segment together with its feeding artery and draining vein
OLD_REGIONS = {}
for region, ids in {
    "head/neck": (6, 7, 9, 81, 83),
    "arm R": (5, 10, 11, 14, 15, 20, 21, 27, 65, 69, 75, 82),
    "arm L": (12, 16, 17, 22, 23, 28, 29, 33, 64, 68, 74, 80),
    "trunk wall/heart": (18, 24, 87),
    "lung": (57, 61, 94),
    "liver": (32, 36, 84, 90),
    "spleen": (25, 30, 76),
    "GI tract": (35, 39, 77),
    "kidneys": (37, 40, 86),
    "pelvis": (43, 45, 47, 51, 70, 72),
    "leg R": (46, 50, 52, 55, 56, 60, 63, 67, 73),
    "leg L": (44, 48, 49, 53, 54, 59, 62, 66, 71),
}.items():
    OLD_REGIONS.update({i: region for i in ids})


def read_cfg(path):
    """option = value lines of a config as dict (comments removed)."""
    cfg = {}
    for line in open(path):
        line = line.split("#")[0].strip()
        if "=" in line:
            k, v = (s.strip() for s in line.split("=", 1))
            cfg[k] = v
    return cfg


def cfg_path(cfg, key):
    # config paths are relative to a directory one level below simulator/ (e.g. simulator/run)
    return os.path.normpath(os.path.join(ROOT, "run", cfg[key]))


def lengths_of(vessel_csv):
    """vessel ID -> length in cm of a network CSV."""
    out = {}
    for r in csv.reader(open(vessel_csv)):
        if not r or not r[0].strip().isdigit():
            continue
        a = [float(x) for x in r[2:5]]
        b = [float(x) for x in r[5:8]]
        out[int(r[0])] = sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
    return out


def bp3d_regions(transitions_csv):
    """vessel ID -> body region for the BP3D model (arteries: capillary beds
    they lead to, veins: beds they drain, both flow-weighted)."""
    vessels = os.path.join(BP3D, "vessels_closed.csv")
    meta_csv = os.path.join(BP3D, "vessels_closed_meta.csv")
    starts, ends, kinds, _ = mt.read_model(vessels, meta_csv)
    meta = {int(r["ID"]): r for r in csv.DictReader(open(meta_csv))}
    succ = mt.successors(starts, ends)
    pmap = {}
    for r in csv.reader(open(transitions_csv)):
        if r and r[0].strip().isdigit():
            pmap[(int(r[0]), int(r[1]))] = float(r[2])
    prob = {v: ([pmap[(v, w)] for w in s] if len(s) > 1 else [1.0] * len(s))
            for v, s in succ.items()}
    first = mt.read_groups(os.path.join(BP3D, "flow_icrp89_groups.csv"))
    bed = {}
    for v, m in meta.items():
        if m["origin"] != "capillary":
            continue
        region = m["label"].split(":")[-1].strip()
        bed[v] = COARSE["lung" if region == "lung" else
                        "liver" if region == "liver" else first[v]]
    heart = {v for v, m in meta.items() if m["origin"] == "heart"}
    pulmonary = {v for v, m in meta.items() if m["circuit"] == "pulmonary"}
    systemic_art = {v for v in succ if kinds[v] == 0 and v not in heart
                    and v not in pulmonary}
    systemic_ven = {v for v in succ if kinds[v] == 1 and v not in heart
                    and v not in pulmonary}
    # arteries: where the flow goes (first bed reached)
    down = {v: collections.Counter() for v in systemic_art}
    for _ in range(5000):
        change = 0.0
        for v in systemic_art:
            new = collections.Counter()
            for w, p in zip(succ[v], prob[v]):
                if w in systemic_art:
                    for g, x in down[w].items():
                        new[g] += p * x
                elif w in bed:
                    new[bed[w]] += p
            change += sum(abs(new[g] - down[v][g])
                          for g in set(new) | set(down[v]))
            down[v] = new
        if change < 1e-12:
            break
    # veins: where the flow comes from (last bed passed), flow-weighted
    pi = mt.stationary(succ, prob)
    pred = collections.defaultdict(list)
    for v, s in succ.items():
        for w, p in zip(s, prob[v]):
            pred[w].append((v, p))
    up = {v: collections.Counter() for v in systemic_ven}
    for _ in range(5000):
        change = 0.0
        for v in systemic_ven:
            new = collections.Counter()
            inflow = sum(pi[u] * p for u, p in pred[v])
            for u, p in pred[v]:
                f = pi[u] * p / inflow if inflow > 0 else 0.0
                if u in bed:
                    new[bed[u]] += f
                elif u in systemic_ven:
                    for g, x in up[u].items():
                        new[g] += f * x
            change += sum(abs(new[g] - up[v][g])
                          for g in set(new) | set(up[v]))
            up[v] = new
        if change < 1e-12:
            break
    out = {}
    for v in succ:
        if v in heart:
            out[v] = "central"
        elif v in pulmonary:
            out[v] = "lung"
        elif v in bed:
            out[v] = bed[v]
        else:
            comp = down.get(v) or up.get(v) or {}
            tot = sum(comp.values())
            g, x = max(comp.items(), key=lambda t: t[1]) if comp else (None, 0)
            out[v] = g if tot > 0 and x / tot >= 0.5 else "central"
    return out


def old_regions(vessel_csv):
    return {v: OLD_REGIONS.get(v, "central") for v in lengths_of(vessel_csv)}


def analyse(prefix, region, length, duration):
    """Per region: number of vessels, length, first arrival, times at which
    50 % and 90 % of the vessel length was reached, final coverage."""
    first = {int(r["vessel"]): float(r["first_entry"])
             for r in csv.DictReader(open(prefix + "_entries.csv"))}
    res = {}
    for g in REGIONS:
        vs = [v for v, r in region.items() if r == g]
        if not vs:
            continue
        total = sum(length[v] for v in vs)
        hits = sorted((first[v], length[v]) for v in vs if v in first)
        arrival = hits[0][0] if hits else None
        acc, t50, t90 = 0.0, None, None
        for t, l in hits:
            acc += l
            if t50 is None and acc >= 0.5 * total:
                t50 = t
            if t90 is None and acc >= 0.9 * total:
                t90 = t
        res[g] = {"vessels": len(vs), "length_cm": total,
                  "arrival": arrival, "t50": t50, "t90": t90,
                  "coverage": acc / total if total else None}
    return res


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    rundir = argv[0]
    manifest = open(os.path.join(rundir, "manifest.txt")).read()
    duration = int(manifest.split("duration: ")[1].split()[0])
    models = argv[1:] or sorted({os.path.basename(p).rsplit("_s", 1)[0]
                                 for p in glob.glob(os.path.join(
                                     rundir, "*_entries.csv"))})
    summary, rows = {}, []
    for m in models:
        cfg = read_cfg(cm.config_file(os.path.join(ROOT, "configs"), m))
        vessel_csv = cfg_path(cfg, "networkFile")
        length = lengths_of(vessel_csv)
        if m.startswith("old95"):
            region = old_regions(vessel_csv)
        else:
            region = bp3d_regions(cfg_path(cfg, "transitionsFile"))
        runs = sorted(glob.glob(os.path.join(rundir, f"{m}_s*_entries.csv")))
        per = [analyse(p[:-len("_entries.csv")], region, length, duration)
               for p in runs]
        summary[m] = {}
        for g in REGIONS:
            if g not in per[0]:
                continue
            vals = {k: [r[g][k] for r in per] for k in
                    ("arrival", "t50", "t90", "coverage")}
            med = {k: (statistics.median(x) if all(y is not None for y in x)
                       else None) for k, x in vals.items()}
            summary[m][g] = {"vessels": per[0][g]["vessels"],
                             "length_cm": round(per[0][g]["length_cm"], 1),
                             "runs": len(per), **med}
            rows.append([m, g, per[0][g]["vessels"],
                         round(per[0][g]["length_cm"], 1),
                         *(("" if med[k] is None else round(med[k], 4))
                           for k in ("arrival", "t50", "t90", "coverage"))])
    with open(os.path.join(rundir, "region_coverage.csv"), "w",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "region", "vessels", "length_cm",
                    "arrival_s_median", "t50_s_median", "t90_s_median",
                    "coverage_median"])
        w.writerows(rows)
    json.dump(summary, open(os.path.join(rundir, "region_coverage.json"),
                            "w"), indent=1)
    if len(models) == 2:
        labels = [LABELS.get(m, m) for m in models]
        plot(summary, models, labels, ["#7f8c8d", "#c0392b"],
             os.path.join(rundir, "region_coverage"))
    fmt = lambda x: "  -  " if x is None else f"{x:5.0f}"
    for m, s in summary.items():
        print(f"\n{m}  (median over runs; times in s)")
        print(f"  {'region':18s} {'n':>5s} {'len m':>6s} {'arr':>5s} "
              f"{'t50':>5s} {'t90':>5s} {'cov %':>6s}")
        for g, r in s.items():
            print(f"  {g:18s} {r['vessels']:5d} {r['length_cm']/100:6.1f} "
                  f"{fmt(r['arrival'])} {fmt(r['t50'])} {fmt(r['t90'])} "
                  f"{100*r['coverage']:6.1f}")


def plot(summary, models, labels, colors, prefix):
    """Coverage at the end and time to 50 % of the region's length."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    regions = [g for g in REGIONS if all(g in summary[m] for m in models)]
    fig, axs = plt.subplots(1, 2, figsize=(9, 4.2), sharey=True)
    k = len(models)
    for i, (m, lab, c) in enumerate(zip(models, labels, colors)):
        ys = [j + (i - (k - 1) / 2) * 0.38 for j in range(len(regions))]
        cov = [100 * summary[m][g]["coverage"] for g in regions]
        t50 = [summary[m][g]["t50"] for g in regions]
        axs[0].barh(ys, cov, height=0.36, color=c, label=lab)
        axs[1].barh(ys, [t if t is not None else 0 for t in t50],
                    height=0.36, color=c)
        for y, t in zip(ys, t50):
            if t is None:
                axs[1].text(1, y, "not reached", va="center", fontsize=7)
    axs[0].set_yticks(range(len(regions)))
    axs[0].set_yticklabels(regions, fontsize=8)
    axs[0].invert_yaxis()
    axs[0].set_xlabel("share of the region's vessel length entered\n"
                      "after 30 min [%]")
    axs[1].set_xlabel("time until 50 % of the region's\n"
                      "vessel length was entered [s]")
    fig.legend(*axs[0].get_legend_handles_labels(), loc="upper center",
               bbox_to_anchor=(0.5, 0.94), ncol=k, fontsize=8, frameon=False)
    for ax in axs:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="x", color="#dddddd", lw=0.6)
    fig.suptitle("Coverage on the same coarse grid (13 body regions; "
                 "median of 10 runs, 1000 particles)", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    for ext in ["png", "pdf", "svg"]:
        fig.savefig(f"{prefix}.{ext}", dpi=150)


if __name__ == "__main__":
    main()
