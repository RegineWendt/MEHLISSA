#!/usr/bin/env python3
"""Rarely visited vessels in the long run (BP3D, ICRP 89, threshold law).

Sums the vessel entries of all seeds of a run directory (*_entries.csv from
--flowLog) and compares them with the stationary flow of the jump chain
(simulator/evaluation/flow_report.py): expected entries of a vessel =
stationary share x all entries. Reports the explicit vessels (Kind 0/1)
never entered, the Poisson expectation of that number (sum of exp(-E)),
their expected entries and diameters, and observed/expected for vessels
with at least 50 expected entries.
Usage: long_run.py RUN_DIR CONFIG_NAME DURATION_S -o OUT.json
"""
import argparse
import csv
import glob
import json
import math
import os
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.join(HERE, "..", "..", "..", "simulator")
sys.path.insert(0, os.path.join(SIM, "evaluation"))
import compare_models as cm   # noqa: E402
import flow_report as fr      # noqa: E402


def cfg_value(path, key):
    """Value of one option in a MEHLISSA config file."""
    for line in open(path):
        k, _, v = line.partition("=")
        if k.strip() == key:
            return v.split("#")[0].strip()
    raise KeyError(key)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("run_dir")
    ap.add_argument("config", help="config name, e.g. bp3d_icrp_vk")
    ap.add_argument("duration", type=int)
    ap.add_argument("-o", "--output", required=True)
    a = ap.parse_args()
    cfg = cm.config_file(os.path.join(SIM, "configs"), a.config)
    run = os.path.join(SIM, "run")       # config paths are relative to it
    vessels = os.path.normpath(os.path.join(run, cfg_value(cfg, "networkFile")))
    trans = os.path.normpath(os.path.join(run, cfg_value(cfg, "transitionsFile")))
    meta = {int(r["ID"]): r for r in csv.DictReader(open(
        vessels.replace(".csv", "_meta.csv")))}
    succ, kinds = fr.read_vessels(vessels)
    pi = fr.stationary(succ, fr.read_transitions(trans, succ))
    files = sorted(glob.glob(os.path.join(a.run_dir, f"{a.config}_s*_entries.csv")))
    entries = dict.fromkeys(succ, 0)
    for f in files:
        for r in csv.DictReader(open(f)):
            entries[int(r["vessel"])] += int(r["entries"])
    total = sum(entries.values())
    expl = [v for v in succ if kinds[v] != 2]
    exp = {v: pi[v] * total for v in expl}
    never = [v for v in expl if entries[v] == 0]
    length = {v: float(meta[v]["length_cm"]) for v in expl}
    ratio = [entries[v] / exp[v] for v in expl if exp[v] >= 50]
    q = statistics.quantiles(ratio, n=20)
    diam = sorted(float(meta[v]["diameter_cm"]) for v in never)
    out = {
        "seeds": len(files), "duration_s": a.duration,
        "explicit_vessels": len(expl), "never_visited": len(never),
        "never_length_m": round(sum(length[v] for v in never) / 100, 2),
        "poisson_expected_never": round(sum(math.exp(-exp[v]) for v in expl), 1),
        "expected_visits_of_never_max": round(max((exp[v] for v in never), default=0), 2),
        "expected_visits_of_never_sum": round(sum(exp[v] for v in never), 1),
        "obs_over_exp_median": round(statistics.median(ratio), 3),
        "obs_over_exp_p5": round(q[0], 3), "obs_over_exp_p95": round(q[-1], 3),
        "never_diam_max_cm": round(diam[-1], 2) if diam else None,
        "never_diam_median_cm": round(statistics.median(diam), 2) if diam else None,
        "coverage_length": round(1 - sum(length[v] for v in never)
                                 / sum(length.values()), 4),
        "never_ids": sorted(never),
    }
    json.dump(out, open(a.output, "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "never_ids"}, indent=1))


if __name__ == "__main__":
    main()
