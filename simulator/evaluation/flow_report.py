#!/usr/bin/env python3
"""Plausibility report for a MEHLISSA run with --flowLog.

Reads the vessel CSV, the transitions file and the two flow logs and prints
  1. half circuits (left->right pump = systemic, right->left = pulmonary):
     count, duration, number of Kind-2 passages (0 would be a shortcut),
  2. full circuits (left pump -> left pump) per particle,
  3. vessel entries compared with the expected flow share. The expected share
     is the stationary distribution of the jump chain defined by the
     transition probabilities (flow conservation at every node). Observed and
     expected shares should agree; vessels without entries should be those
     with a very small expected share.

Usage:
  flow_report.py --vessels V.csv --transitions T.csv --log PREFIX
                 --left ID --right ID [--meta META.csv] [--json OUT.json]
"""
import argparse
import collections
import csv
import json
import statistics


def read_vessels(path):
    """Successors (exact end = start match) and Kind of every vessel."""
    starts, ends, kinds = {}, {}, {}
    for row in csv.reader(open(path)):
        if row and row[0].strip():
            vid = int(row[0])
            kinds[vid] = int(row[1])
            starts[vid] = tuple(float(x) for x in row[2:5])
            ends[vid] = tuple(float(x) for x in row[5:8])
    by_start = collections.defaultdict(list)
    for vid in sorted(starts):
        by_start[starts[vid]].append(vid)
    succ = {vid: by_start[ends[vid]] for vid in starts}
    return succ, kinds


def read_transitions(path, succ):
    """Probabilities per (from, to); same defaults as MEHLISSA."""
    prob = {v: [1.0] + [0.0] * (len(n) - 1) for v, n in succ.items()}
    lines = open(path).read().splitlines()
    if lines and lines[0].startswith("from_id"):
        for line in lines[1:]:
            f, t, p = line.split(",")[:3]
            f, t = int(f), int(t)
            prob[f][succ[f].index(t)] = float(p)
    else:  # legacy id,p1,p2
        for line in lines:
            parts = [x for x in line.split(",") if x.strip()]
            if len(parts) >= 3:
                v = int(float(parts[0]))
                prob[v][0] = float(parts[1])
                if len(succ[v]) > 1:
                    prob[v][1] = float(parts[2])
    return prob


def stationary(succ, prob, iterations=20000):
    """Stationary distribution of the jump chain (power iteration)."""
    ids = sorted(succ)
    pi = {v: 1.0 / len(ids) for v in ids}
    for _ in range(iterations):
        new = dict.fromkeys(ids, 0.0)
        for v in ids:
            for w, p in zip(succ[v], prob[v]):
                new[w] += pi[v] * p
        # damping-free iteration on an aperiodic chain; average two steps to
        # avoid oscillation on periodic parts
        delta = sum(abs(new[v] - pi[v]) for v in ids)
        pi = {v: 0.5 * (pi[v] + new[v]) for v in ids}
        if delta < 1e-12:
            break
    total = sum(pi.values())
    return {v: x / total for v, x in pi.items()}


def summary(values):
    q = statistics.quantiles(values, n=4)
    return {"n": len(values), "median": statistics.median(values),
            "q1": q[0], "q3": q[2], "min": min(values), "max": max(values)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vessels", required=True)
    ap.add_argument("--transitions", required=True)
    ap.add_argument("--log", required=True, help="prefix given to --flowLog")
    ap.add_argument("--left", type=int, required=True)
    ap.add_argument("--right", type=int, required=True)
    ap.add_argument("--meta")
    ap.add_argument("--json")
    args = ap.parse_args()

    succ, kinds = read_vessels(args.vessels)
    prob = read_transitions(args.transitions, succ)
    meta = {}
    if args.meta:
        meta = {int(r["ID"]): r for r in csv.DictReader(open(args.meta))}
    out = {}

    halves = list(csv.DictReader(open(args.log + "_halfcircuits.csv")))
    for name, a, b in [("systemic", args.left, args.right),
                       ("pulmonary", args.right, args.left)]:
        rs = [r for r in halves if int(r["from_pump"]) == a
              and int(r["to_pump"]) == b]
        k2 = collections.Counter(int(r["kind2_passed"]) for r in rs)
        out[name] = {"duration_s": summary([float(r["duration"]) for r in rs]),
                     "kind2_passed": dict(sorted(k2.items()))}
        print(f"{name:9s} half circuits: {out[name]['duration_s']}")
        print(f"          Kind-2 passages: {out[name]['kind2_passed']}")
        if k2.get(0):
            print(f"          WARNING: {k2[0]} half circuits without Kind-2 "
                  "passage (shortcut)")

    # full circuits: left pump -> right pump -> left pump of one particle
    by_particle = collections.defaultdict(list)
    for r in halves:
        by_particle[int(r["particle"])].append(r)
    full = []
    for rs in by_particle.values():
        rs.sort(key=lambda r: float(r["t_start"]))
        for x, y in zip(rs, rs[1:]):
            if int(x["from_pump"]) == args.left and int(y["to_pump"]) == args.left:
                full.append(float(y["t_end"]) - float(x["t_start"]))
    out["full_circuit_s"] = summary(full)
    print(f"full circuits (left pump -> left pump): {out['full_circuit_s']}")

    entries = {int(r["vessel"]): int(r["entries"])
               for r in csv.DictReader(open(args.log + "_entries.csv"))}
    pi = stationary(succ, prob)
    total = sum(entries.values())
    obs = {v: entries.get(v, 0) / total for v in succ}
    never = [v for v in succ if entries.get(v, 0) == 0]
    exp_never = sorted(pi[v] * total for v in never)
    big = [(abs(obs[v] - pi[v]), v) for v in succ]
    big.sort(reverse=True)
    out["entries"] = {
        "vessels": len(succ), "entered": len(succ) - len(never),
        "never_entered": len(never),
        "expected_entries_of_never_entered_max": exp_never[-1] if never else 0,
        "max_abs_diff_share_obs_vs_expected": big[0][0],
    }
    print(f"vessels entered: {len(succ) - len(never)} of {len(succ)}")
    if never:
        print(f"never entered: {len(never)}; their expected number of "
              f"entries in this run: median {statistics.median(exp_never):.2f},"
              f" max {exp_never[-1]:.2f}")
        cnt = collections.Counter(
            (meta[v]["origin"], meta[v]["circuit"]) if v in meta
            else (f"Kind {kinds[v]}", "") for v in never)
        print("never entered by origin/circuit:", dict(cnt.most_common()))
    print(f"largest |observed - expected| entry share: {big[0][0]:.2e} "
          f"(vessel {big[0][1]})")
    if args.json:
        out["expected_share"] = {str(v): pi[v] for v in succ}
        json.dump(out, open(args.json, "w"), indent=1)


if __name__ == "__main__":
    main()
