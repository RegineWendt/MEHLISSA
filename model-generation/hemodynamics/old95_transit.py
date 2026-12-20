#!/usr/bin/env python3
"""Virtual indicator transit times through the organs of the 95-vessel model.

Counterpart of virtual_transit.py --times for the old model, with the
same statistics (mean, median, P5, P95, mode from a smoothed 0.25-s
histogram), the same stream factors and the same convention: a particle
starts at the entry of the inflow vessel, its time includes the inflow
vessel and everything up to (not including) the outflow vessel.

The old model has one organ segment per organ, so the measuring sites are:
  brain      A. carotis communis (6, 7)  -> Head (9)      -> V. jugularis int. (81, 83)
  intestine  A. mesenterica (35)         -> Intestine (39) -> V. portae (84)
  kidney     A. renalis (37)             -> Kidneys (40)   -> V. renalis (86)
  lung       right heart (58)            -> Lung (61)      -> left heart (2)
There is only one kidney and the inflow to the head is the common carotid
artery (there is no internal carotid artery).

Usage:
  old95_transit.py published -o organ_check_old95_published.json
  old95_transit.py icrp      -o organ_check_old95_icrp.json
"""
import argparse
import csv
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_transitions as mt  # noqa: E402
from virtual_transit import STREAM_FACTORS, MEASURED, stats  # noqa: E402

DATA = os.path.join(HERE, "..", "..", "models", "old95")
SPEED = {0: 10.0, 1: 3.7}  # cm/s, published MEHLISSA constants

SITES = {
    "brain": ([6, 7], {81, 83}),
    "intestine": ([35], {84}),
    "kidney": ([37], {86}),
    "lung (CEUS)": ([58], {2}),
    "lung (MRI)": ([58], {2}),
}
PARAMS = {
    # transitions, transit time file (None = type constants), heart, kind 2
    "published": ("95_transitions.csv", None, 0.8, 4.0),
    "icrp": ("95_transitions_icrp89.csv", "95_times_icrp89_sf.csv", 2.062,
             None),
}


def read_network():
    """Kind, start and end point of every vessel of the 95-vessel model."""
    kinds, starts, ends = {}, {}, {}
    for r in csv.reader(open(os.path.join(DATA, "95_vasculature.csv"))):
        if r and r[0].strip():
            v = int(r[0])
            kinds[v] = int(r[1])
            starts[v] = tuple(float(x) for x in r[2:5])
            ends[v] = tuple(float(x) for x in r[5:8])
    return kinds, starts, ends


def read_prob(name, succ):
    """Transition probabilities per vessel in successor order (both file formats)."""
    path = os.path.join(DATA, name)
    prob = {v: [1.0] + [0.0] * (len(n) - 1) for v, n in succ.items() if n}
    with open(path) as f:
        first = f.readline()
    if first.startswith("from_id"):
        p = {}
        for r in csv.DictReader(open(path)):
            p.setdefault(int(r["from_id"]), {})[int(r["to_id"])] = \
                float(r["probability"])
        for v, d in p.items():
            prob[v] = [d.get(w, 0.0) for w in succ[v]]
    else:  # legacy format: id, p(successor 1), p(successor 2)
        for r in csv.reader(open(path)):
            vals = [x.strip() for x in r if x.strip()]
            if vals:
                v = int(vals[0])
                prob[v] = [float(x) for x in vals[1:1 + len(succ[v])]]
    return prob


def times_of(param, kinds, starts, ends):
    """Transit time of every vessel for a parameter set (see PARAMS)."""
    _, tfile, heart, k2 = PARAMS[param]
    t = {}
    for v, k in kinds.items():
        if v in (2, 58):
            t[v] = heart
        elif k == 2:
            t[v] = k2
        else:
            d = sum((a - b) ** 2 for a, b in zip(starts[v], ends[v])) ** 0.5
            t[v] = d / SPEED[k]
    if tfile:
        for r in csv.DictReader(line for line in open(os.path.join(DATA, tfile))
                                if not line.startswith("#")):
            v = int(r["id"])
            if v not in (2, 58):
                t[v] = float(r["transit_time_s"])
    return t


def walk(succ, prob, t, src, dst, n, rng, heart, stop_at_heart=True):
    """Monte Carlo transit times from a random vessel of src to the first vessel
    of dst, divided by a random stream velocity factor."""
    out = []
    for _ in range(n):
        v = rng.choice(src)
        f = rng.choice(STREAM_FACTORS)
        T = 0.0
        for _ in range(5000):
            T += t[v]
            nx = succ[v]
            w = rng.choices(nx, weights=prob[v])[0] if len(nx) > 1 else nx[0]
            if w in dst:
                out.append(T / f)
                break
            if stop_at_heart and w in heart:
                break
            v = w
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("param", choices=sorted(PARAMS))
    ap.add_argument("-n", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("-o", "--output")
    a = ap.parse_args(argv)
    kinds, starts, ends = read_network()
    succ = mt.successors(starts, ends)
    prob = read_prob(PARAMS[a.param][0], succ)
    t = times_of(a.param, kinds, starts, ends)
    out = {}
    for organ, (src, dst) in SITES.items():
        m = MEASURED["kidney R" if organ == "kidney" else organ]
        lung = organ.startswith("lung")
        res = walk(succ, prob, t, src, dst, a.n, random.Random(a.seed),
                   {2, 58}, stop_at_heart=not lung)
        s = stats(res)
        out[organ] = dict(s, measured=[m["lo"], m["hi"]], stat=m["stat"],
                          reached=len(res))
        flag = "ok" if m["lo"] <= s[m["stat"]] <= m["hi"] else "OUTSIDE"
        print(f"{organ:12s} {m['stat']} {s[m['stat']]:5.2f} s  (P5 "
              f"{s['p5']:.1f}, median {s['median']:.1f}, P95 {s['p95']:.1f})"
              f"  measured {m['lo']}-{m['hi']} s  {flag}  n={len(res)}")
    if a.output:
        json.dump(out, open(a.output, "w"), indent=1)


if __name__ == "__main__":
    main()
