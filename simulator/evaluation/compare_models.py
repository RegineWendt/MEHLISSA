#!/usr/bin/env python3
"""Compare transport runs of the old and the BP3D model.

Reads the flow logs written by run_comparison.sh and reports, per model as
mean and standard deviation over the seeds:
  - circulation time (left pump -> left pump), systemic and pulmonary half
    circuits (medians per run),
  - share of systemic half circuits that pass two capillary beds (portal),
  - coverage: share of vessels and of total vessel length entered at least
    once, at the end and over time,
  - observed distribution of systemic flow over the region groups (first
    capillary bed of each systemic half circuit),
  - run time (wall clock; runs were executed in parallel).
Writes summary.json and a figure.

Usage: compare_models.py <run-dir> [--figure PREFIX]
"""
import argparse
import collections
import csv
import glob
import json
import math
import os
import re
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
BP3D = os.path.join(ROOT, "..", "models", "bp3d")

# old 95-vessel model: organ ID -> region group (names from the vessel
# overview table of the old model, see region_targets_old95.csv)
OLD_GROUPS = {9: "head/neck", 40: "kidneys", 30: "abdominal organs",
              36: "abdominal organs", 39: "abdominal organs",
              24: "trunk wall/heart"}
OLD_GROUPS.update({i: "arms" for i in (11, 15, 17, 21, 23, 27, 29, 33)})
OLD_GROUPS.update({i: "pelvis/legs" for i in (47, 49, 51, 52, 54, 56, 59, 60)})
GROUPS = ["head/neck", "kidneys", "abdominal organs", "arms", "pelvis/legs",
          "trunk wall/heart"]
PUMPS = {"old95": (2, 58)}


def read_cfg(path):
    """option = value lines of a config as dict (comments removed)."""
    cfg = {}
    for line in open(path):
        line = line.split("#")[0].strip()
        if "=" in line:
            k, v = (x.strip() for x in line.split("=", 1))
            cfg[k] = v
    return cfg


def config_file(configs_dir, model):
    """Path of configs/transport_<model>.cfg, also found in configs/variants/."""
    p = os.path.join(configs_dir, f"transport_{model}.cfg")
    if os.path.exists(p):
        return p
    return os.path.join(configs_dir, "variants", f"transport_{model}.cfg")


def vessel_lengths(network):
    """vessel ID -> (Kind, length in cm) of a network CSV."""
    out = {}
    for row in csv.reader(open(network)):
        if row and row[0].strip():
            a = [float(x) for x in row[2:5]]
            b = [float(x) for x in row[5:8]]
            out[int(row[0])] = (int(row[1]), math.dist(a, b))
    return out


def region_of(model, meta):
    """Function vessel ID -> region group of a capillary bed for a model."""
    if model.startswith("old95"):
        return lambda v: OLD_GROUPS.get(v)
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "mt", os.path.join(ROOT, "..", "model-generation", "hemodynamics",
                     "make_transitions.py"))
    mt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mt)
    return lambda v: mt.REGION_GROUPS.get(
        meta[v]["label"].split(":")[-1].strip()) if v in meta else None


def analyse_run(prefix, left, right, lengths, region, duration):
    """Circulation times, portal share, coverage over time and region
    distribution of one run (flow log prefix)."""
    halves = list(csv.DictReader(open(prefix + "_halfcircuits.csv")))
    sys_h = [r for r in halves if int(r["from_pump"]) == left]
    pul_h = [r for r in halves if int(r["from_pump"]) == right]
    by_p = collections.defaultdict(list)
    for r in halves:
        by_p[r["particle"]].append(r)
    full = []
    for rs in by_p.values():
        rs.sort(key=lambda r: float(r["t_start"]))
        for x, y in zip(rs, rs[1:]):
            if int(x["from_pump"]) == left and int(y["to_pump"]) == left:
                full.append(float(y["t_end"]) - float(x["t_start"]))
    reg = collections.Counter(region(int(r["first_kind2"])) for r in sys_h)
    n_reg = sum(v for k, v in reg.items() if k)
    entries = list(csv.DictReader(open(prefix + "_entries.csv")))
    first = {int(r["vessel"]): float(r["first_entry"]) for r in entries}
    # vessels in which particles start count as covered from t = 0
    total_len = sum(l for k, l in lengths.values())
    times = list(range(0, duration + 1, 10))
    cov_n = [sum(1 for t0 in first.values() if t0 <= t) / len(lengths)
             for t in times]
    cov_l = [sum(lengths[v][1] for v, t0 in first.items() if t0 <= t)
             / total_len for t in times]
    return {
        "full_median": statistics.median(full),
        "full_mean": statistics.mean(full),
        "systemic_median": statistics.median(float(r["duration"])
                                             for r in sys_h),
        "pulmonary_median": statistics.median(float(r["duration"])
                                              for r in pul_h),
        "two_beds_share": sum(int(r["kind2_passed"]) >= 2 for r in sys_h)
        / len(sys_h),
        "no_bed": sum(int(r["kind2_passed"]) == 0 for r in halves),
        "region_share": {g: reg.get(g, 0) / n_reg for g in GROUPS},
        "coverage_vessels": cov_n[-1], "coverage_length": cov_l[-1],
        "coverage_curve_vessels": cov_n, "coverage_curve_length": cov_l,
        "times": times, "full": full,
        "seed": int(re.search(r"_s(\d+)$", prefix).group(1)),
    }


def write_tables(summary, rundir):
    """Per-run metrics and coverage curves as CSV (small enough to commit;
    the raw flow logs are not)."""
    keys = ["full_median", "full_mean", "systemic_median", "pulmonary_median",
            "two_beds_share", "no_bed", "coverage_vessels", "coverage_length"]
    with open(os.path.join(rundir, "per_run.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "seed"] + keys + [f"share_{g}" for g in GROUPS])
        for m, s in sorted(summary.items()):
            for seed, r in enumerate(s["_runs"], 1):
                w.writerow([m, r["seed"]] + [r[k] for k in keys]
                           + [r["region_share"][g] for g in GROUPS])
    with open(os.path.join(rundir, "coverage_curves.csv"), "w",
              newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "seed", "time_s", "coverage_vessels",
                    "coverage_length"])
        for m, s in sorted(summary.items()):
            for r in s["_runs"]:
                for t, cn, cl in zip(r["times"], r["coverage_curve_vessels"],
                                     r["coverage_curve_length"]):
                    w.writerow([m, r["seed"], t, cn, cl])


def mean_sd(values):
    return (statistics.mean(values),
            statistics.stdev(values) if len(values) > 1 else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rundir")
    ap.add_argument("--figure")
    args = ap.parse_args()
    manifest = open(os.path.join(args.rundir, "manifest.txt")).read()
    duration = int(re.search(r"duration: (\d+)", manifest).group(1))
    runtime = collections.defaultdict(list)
    for row in csv.reader(open(os.path.join(args.rundir, "runtime.csv"))):
        runtime[row[0]].append(float(row[2]))
    meta = {int(r["ID"]): r for r in csv.DictReader(
        open(os.path.join(BP3D, "vessels_closed_meta.csv")))}
    summary = {}
    for model in sorted(runtime):
        cfg = read_cfg(config_file(os.path.join(ROOT, "configs"), model))
        net = os.path.normpath(os.path.join(ROOT, "run", cfg["networkFile"]))
        lengths = vessel_lengths(net)
        left, right = int(cfg["leftHeart"]), int(cfg["rightHeart"])
        region = region_of(model, meta)
        runs = [analyse_run(p[:-len("_entries.csv")], left, right, lengths,
                            region, duration)
                for p in sorted(glob.glob(os.path.join(
                    args.rundir, f"{model}_s*_entries.csv")))]
        s = {"runs": len(runs),
             "vessels": len(lengths),
             "vessel_length_m": sum(l for k, l in lengths.values()) / 100,
             "runtime_s": mean_sd(runtime[model])}
        for key in ["full_median", "full_mean", "systemic_median",
                    "pulmonary_median",
                    "two_beds_share", "coverage_vessels", "coverage_length"]:
            s[key] = mean_sd([r[key] for r in runs])
        s["no_bed_total"] = sum(r["no_bed"] for r in runs)
        s["region_share"] = {g: mean_sd([r["region_share"][g] for r in runs])
                             for g in GROUPS}
        s["_runs"] = runs
        summary[model] = s
        print(f"== {model}: {s['runs']} runs, {s['vessels']} vessels, "
              f"{s['vessel_length_m']:.1f} m")
        for key in ["full_median", "full_mean", "systemic_median",
                    "pulmonary_median", "two_beds_share", "coverage_vessels",
                    "coverage_length", "runtime_s"]:
            m, sd = s[key]
            print(f"  {key:18s} {m:9.3f} ± {sd:.3f}")
        print(f"  half circuits without capillary bed: {s['no_bed_total']}")
        print("  region share (systemic, first bed): " + ", ".join(
            f"{g} {100 * m:.1f}±{100 * sd:.1f}"
            for g, (m, sd) in s["region_share"].items()))
    out = {m: {k: v for k, v in s.items() if not k.startswith("_")}
           for m, s in summary.items()}
    json.dump(out, open(os.path.join(args.rundir, "summary.json"), "w"),
              indent=1)
    write_tables(summary, args.rundir)
    if args.figure:
        figure(summary, args.figure)


def figure(summary, prefix):
    """Figure: circulation time histogram, coverage over time, region shares."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = {"old95": "95-vessel model", "bp3d_hybrid_d3": "BP3D, hybrid d³",
             "bp3d_hybrid_d2": "BP3D, hybrid d²"}
    colors = {"old95": "#7f8c8d", "bp3d_hybrid_d3": "#c0392b",
              "bp3d_hybrid_d2": "#e59866"}
    order = [m for m in ["old95", "bp3d_hybrid_d3", "bp3d_hybrid_d2"]
             if m in summary]
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.4))
    ax = axs[0]
    for m in order:
        allf = [x for r in summary[m]["_runs"] for x in r["full"]]
        ax.hist(allf, bins=range(0, 130, 2), density=True, alpha=0.5,
                color=colors[m], label=f"{names[m]}: median "
                f"{summary[m]['full_median'][0]:.1f} s")
    ax.set_xlabel("circulation time, left heart -> left heart [s]")
    ax.set_ylabel("density")
    ax.legend(fontsize=8)
    ax = axs[1]
    for m in order:
        runs = summary[m]["_runs"]
        t = runs[0]["times"]
        for key, ls in [("coverage_curve_length", "-"),
                        ("coverage_curve_vessels", ":")]:
            mean = [statistics.mean(r[key][i] for r in runs)
                    for i in range(len(t))]
            ax.plot(t, [100 * x for x in mean], ls, color=colors[m],
                    label=f"{names[m]} ({'length' if ls == '-' else 'segments'})")
    ax.set_xlabel("simulation time [s]")
    ax.set_ylabel("vessels entered at least once [%]")
    ax.legend(fontsize=7)
    ax = axs[2]
    w = 0.8 / len(order)
    for i, m in enumerate(order):
        vals = [summary[m]["region_share"][g] for g in GROUPS]
        ax.bar([j + (i - (len(order) - 1) / 2) * w for j in range(len(GROUPS))],
               [100 * v[0] for v in vals], w,
               yerr=[100 * v[1] for v in vals], color=colors[m],
               label=names[m])
    ax.set_xticks(range(len(GROUPS)))
    ax.set_xticklabels(GROUPS, rotation=20, fontsize=8)
    ax.set_ylabel("systemic half circuits, first capillary bed [%]")
    ax.legend(fontsize=8)
    n = summary[order[0]]["runs"]
    fig.suptitle(f"Transport scenario, {n} seeds per model, mean over "
                 "seeds (error bars: standard deviation)", fontsize=10)
    fig.tight_layout()
    for ext in ["png", "pdf", "svg"]:
        fig.savefig(f"{prefix}.{ext}", dpi=150)


if __name__ == "__main__":
    main()
