#!/usr/bin/env python3
"""Why do circulation times spread so much within a body region?

Two complementary views per coarse region (first systemic capillary bed,
regions as in simulator/evaluation/circuit_times.py):

1. Simulation (MEHLISSA half-circuit logs, 1-s resolution): the region is
   split into the ICRP 89 flow groups of its first capillary bed (BP3D) and
   the variance of the full circulation time is split with the law of
   total variance into a between-group part (different organs in one
   region, e.g. brain vs. scalp/face muscle) and a within-group part.

2. Monte Carlo walk on the same graph, transition probabilities and
   transit-time file (no 1-s rounding, no stream factors): every full
   circulation (left pump -> left pump) is split into the time in explicit
   vessels E (arteries, veins, heart) and the time in Kind-2 segments S
   (capillary transitions, including the second bed of the portal route),
   and Var(T) = Var(E) + Var(S) + 2 Cov(E, S) is reported per region.

Usage:
  circuit_spread.py OUTPREFIX NAME:LOGDIR:MODEL [...]
  (MODEL = configuration name, e.g. bp3d_icrp_vk or old95_icrp)
"""
import collections
import csv
import glob
import json
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "simulator", "evaluation"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "model-generation", "hemodynamics"))
import circuit_times as ct  # noqa: E402
import icrp_times as it  # noqa: E402

BP3D = os.path.join(HERE, "..", "..", "..", "models", "bp3d")
RUN = os.path.join(HERE, "..", "..", "..", "simulator", "run")
OLD_GROUP = {9: "head", 40: "kidneys", 36: "liver", 30: "spleen",
             39: "intestine", 24: "chest and back", 47: "pelvis L",
             51: "pelvis R", 49: "hip L", 52: "hip R", 54: "knee L",
             56: "knee R", 59: "foot L", 60: "foot R"}


def read_cfg(model):
    """option = value lines of the config of a model."""
    vals = {}
    configs = os.path.join(HERE, "..", "..", "..", "simulator", "configs")
    path = os.path.join(configs, f"transport_{model}.cfg")
    if not os.path.exists(path):
        path = os.path.join(configs, "variants", f"transport_{model}.cfg")
    for line in open(path):
        line = line.split("#")[0]
        if "=" in line:
            k, v = (x.strip() for x in line.split("=", 1))
            vals[k] = v
    return vals


def group_of(model):
    """Function vessel ID -> flow group of a capillary bed (sides merged)."""
    if model.startswith("old95"):
        return lambda v: OLD_GROUP.get(v, "arm segment")
    groups = {int(r["id"]): r["group"] for r in csv.DictReader(
        line for line in open(os.path.join(BP3D, "flow_icrp89_groups.csv"))
        if not line.startswith("#"))}

    def g(v):
        x = groups.get(v)
        return None if x is None else (x[:-2] if x.endswith((" L", " R"))
                                       else x)
    return g


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))]


def pvar(xs):
    return statistics.pvariance(xs) if len(xs) > 1 else 0.0


def from_logs(d, model):
    """Full circuits of all seeds of a model from the flow logs."""
    left, right = ct.pumps(model)
    region = ct.bed_region(model)
    group = group_of(model)
    rows = []
    for f in sorted(glob.glob(os.path.join(d, f"{model}_s*_halfcircuits.csv"))):
        by_p = collections.defaultdict(list)
        for r in csv.DictReader(open(f)):
            by_p[r["particle"]].append(r)
        for rs in by_p.values():
            rs.sort(key=lambda r: float(r["t_start"]))
            for x, y in zip(rs, rs[1:]):
                if int(x["from_pump"]) == left and int(y["to_pump"]) == left:
                    b = int(x["first_kind2"])
                    rows.append((region(b), group(b),
                                 float(y["t_end"]) - float(x["t_start"])))
    out = {}
    for reg in ct.REGIONS:
        ts = [(g, t) for r, g, t in rows if r == reg]
        if not ts:
            continue
        allt = [t for _, t in ts]
        by_g = collections.defaultdict(list)
        for g, t in ts:
            by_g[g].append(t)
        mean = statistics.mean(allt)
        between = sum(len(v) * (statistics.mean(v) - mean) ** 2
                      for v in by_g.values()) / len(allt)
        within = sum(len(v) * pvar(v) for v in by_g.values()) / len(allt)
        out[reg] = dict(
            n=len(allt), p5=q(allt, .05), median=q(allt, .5),
            p95=q(allt, .95), sd=pvar(allt) ** 0.5,
            between_share=between / max(between + within, 1e-12),
            groups={g: dict(share=len(v) / len(allt), median=q(v, .5),
                            p5=q(v, .05), p95=q(v, .95))
                    for g, v in sorted(by_g.items(), key=lambda kv:
                                       -len(kv[1]))})
    return out


def monte_carlo(model, n, seed=1):
    """Full circuits of a model from a Monte Carlo walk with the config times."""
    cfg = read_cfg(model)
    rel = lambda p: os.path.normpath(os.path.join(RUN, p))  # noqa: E731
    g = it.Graph(rel(cfg["networkFile"]), rel(cfg["transitionsFile"]))
    left, right = int(cfg["leftHeart"]), int(cfg["rightHeart"])
    heart = {int(x) for x in cfg["heartVessels"].split(",")}
    t = {}
    for v, k in g.kinds.items():
        t[v] = (float(cfg.get("kind2TransitTime", 4)) if k == 2 else
                g.length[v] / {0: 10.0, 1: 3.7}[k])
    if "transitTimeFile" in cfg:
        for r in csv.DictReader(line for line in open(rel(cfg["transitTimeFile"]))
                                if not line.startswith("#")):
            t[int(r["id"])] = float(r["transit_time_s"])
    for v in heart:
        t[v] = float(cfg["heartTransitTime"])
    region = ct.bed_region(model)
    cum = {v: (nx, g.prob[v]) for v, nx in g.succ.items() if len(nx) > 1}
    rng = random.Random(seed)
    res = collections.defaultdict(list)
    for _ in range(n):
        v, E, S, first, reached_right = left, 0.0, 0.0, None, False
        while True:
            if g.kinds[v] == 2 and v not in heart:
                S += t[v]
                if first is None and not reached_right:
                    first = v
            else:
                E += t[v]
            if v == right:
                reached_right = True
            nx = g.succ[v]
            w = rng.choices(*cum[v])[0] if v in cum else nx[0]
            if w == left:
                break
            v = w
        res[region(first)].append((E, S))
    out = {}
    for reg in ct.REGIONS:
        xs = res.get(reg)
        if not xs:
            continue
        E = [e for e, _ in xs]
        S = [s for _, s in xs]
        T = [e + s for e, s in xs]
        mE, mS = statistics.mean(E), statistics.mean(S)
        cov = sum((e - mE) * (s - mS) for e, s in xs) / len(xs)
        out[reg] = dict(n=len(xs), mean_T=statistics.mean(T), mean_E=mE,
                        mean_S=mS, sd_T=pvar(T) ** 0.5, var_T=pvar(T),
                        var_E=pvar(E), var_S=pvar(S), cov2=2 * cov,
                        p5_T=q(T, .05), p95_T=q(T, .95))
    return out


def main():
    prefix = sys.argv[1]
    result = {}
    for spec in sys.argv[2:]:
        name, d, model = spec.split(":")
        cfg = read_cfg(model)
        legacy = not open(os.path.normpath(os.path.join(
            RUN, cfg["transitionsFile"]))).readline().startswith("from_id")
        # the Monte Carlo walk needs the from_id,to_id,probability format
        result[name] = dict(logs=from_logs(d, model),
                            mc={} if legacy else monte_carlo(model, 100000))
    json.dump(result, open(prefix + ".json", "w"), indent=1)
    with open(prefix + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "region", "group", "share_in_region",
                    "median_s", "p5_s", "p95_s"])
        for name, r in result.items():
            for reg, x in r["logs"].items():
                for grp, y in x["groups"].items():
                    w.writerow([name, reg, grp, round(y["share"], 4),
                                y["median"], y["p5"], y["p95"]])
    for name, r in result.items():
        print(f"\n== {name}")
        print(f"{'region':18s} {'P5-P95 sim':>11s} {'SD':>5s} {'betw.':>6s}"
              f" | MC: {'E mean':>6s} {'S mean':>6s} {'VarE':>5s} {'VarS':>5s}"
              f" {'2Cov':>5s}  (share of Var T)")
        for reg in ct.REGIONS:
            if reg not in r["logs"]:
                continue
            x, m = r["logs"][reg], r["mc"].get(reg)
            line = (f"{reg:18s} {x['p5']:4.0f}-{x['p95']:<4.0f}   "
                    f"{x['sd']:5.1f} {100 * x['between_share']:5.0f}%")
            if m:
                V = max(m["var_T"], 1e-12)
                line += (f" | {m['mean_E']:6.1f} {m['mean_S']:6.1f} "
                         f"{100 * m['var_E'] / V:4.0f}% {100 * m['var_S'] / V:4.0f}%"
                         f" {100 * m['cov2'] / V:4.0f}%")
            print(line)
            top = list(x["groups"].items())[:4]
            print("    " + "; ".join(f"{g} {100 * y['share']:.0f} % med "
                                     f"{y['median']:.0f} s ({y['p5']:.0f}-"
                                     f"{y['p95']:.0f})" for g, y in top))


if __name__ == "__main__":
    main()
