#!/usr/bin/env python3
"""Transit times of all vessels from the ICRP 89 blood volume distribution
(central volume principle), the same procedure for the 95-vessel and the
BP3D model.

Central volume principle: the mean time blood spends in a compartment per
circulation is T = V / Q. With the ICRP 89 adult male reference values
(blood 5600 g / 1.06 g/ml = 5283 ml, Table 2.8; cardiac output 6.5 l/min,
Table 2.39; blood distribution Table 2.13; regional blood volumes Table
2.14; regional blood flows Table 2.40):

  aorta and large arteries   6 %   ->  2.93 s
  large veins               18 %   ->  8.78 s
  pulmonary                10.5 %  ->  5.12 s (vessels + capillaries)
  heart chambers             9 %   ->  4.39 s
  organ g                    T_g = (blood volume share / flow share) * 48.8 s
                             e.g. brain 1.2/12 -> 4.9 s, kidneys 5.2 s,
                             liver 19.1 s, skeletal muscle 40 s.

Per model, with pi the stationary flux of the transition model (one pass of
the left heart pump per circulation):
  * explicit systemic arteries: one velocity v_A = sum(pi L) / 2.93 s
  * explicit systemic veins (incl. portal): v_V = sum(pi L) / 8.78 s
  * pulmonary arteries/veins: v_A / v_V of the model; the lung transitions
    get the rest of the 5.12 s
  * heart: 4.39 s / (heart segments passed per circulation)
  * capillary transitions / organs of group g: flow-weighted mean T_g.
    In the BP3D model the transitions of a group differ by their entry and
    exit diameters: t_v = t_floor + k_g * S_v, S_v from
    make_kind2_times.side_time (Murray tree below the segmented vessels,
    exponents gamma, alpha, anchored at the model velocities v_A / v_V),
    t_floor the capillary passage (systemic 0.5 s; lung 0.75 s, Nunn 1993),
    k_g per group so that the flow-weighted mean is T_g.
"""
import argparse
import csv
import json
import math
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_kind2_times as k2      # noqa: E402
import make_transitions as mt      # noqa: E402

BLOOD_ML = 5600 / 1.06
CO_ML_S = 6.5 * 1000 / 60
T_TOTAL = BLOOD_ML / CO_ML_S
T_ART, T_VEN = 0.06 * T_TOTAL, 0.18 * T_TOTAL
T_PULM, T_HEART = 0.105 * T_TOTAL, 0.09 * T_TOTAL

# ICRP 89 tissues: (flow % of CO, Table 2.40; blood volume %, Table 2.14)
TISSUE = {"fat": (5, 5), "brain": (12, 1.2), "stomach/oesophagus": (1, 1),
          "small intestine": (10, 3.8), "large intestine": (4, 2.2),
          "coronary": (4, 1), "kidneys": (19, 2), "adrenals": (0.3, 0.06),
          "liver": (25.5, 10), "bronchial": (2.5, 2),
          "skeletal muscle": (17, 14), "pancreas": (1, 0.6),
          "skeleton": (5, 7), "skin": (5, 3), "spleen": (3, 1.4),
          "thyroid": (1.5, 0.06), "lymph nodes": (1.7, 0.2),
          "gonads": (0.05, 0.04), "urinary bladder": (0.06, 0.02),
          "other": (1.39, 1.92)}
# Monahan et al. 2024 (CEUS, healthy, range midpoints): brain 4.2-12.5 s,
# intestine 2.6-10.9 s, kidney 2.2-9 s
MONAHAN = {"brain": 8.35, "small intestine": 6.75, "large intestine": 6.75,
           "kidneys": 5.6}
# MEHLISSA streams (BloodVessel.h, stream_definition): 1 x 100 %,
# 8 x 99 %, 12 x 86 % of the base velocity; particles are spread
# uniformly over the streams. The random +-0-10 % per step averages out.
STREAM_FACTOR = (100 + 8 * 99 + 12 * 86) / (21 * 100)
SOMATIC = ["fat", "skeletal muscle", "skeleton", "skin", "lymph nodes",
           "other"]


def mtt(tissues, extra=()):
    """Mean transit time of a mix of tissues (+ (flow, volume) pairs)."""
    q = sum(TISSUE[t][0] for t in tissues) + sum(e[0] for e in extra)
    v = sum(TISSUE[t][1] for t in tissues) + sum(e[1] for e in extra)
    return v / q * T_TOTAL


def somatic_part(flow_percent):
    """(flow, volume) of a somatic share with the somatic volume/flow."""
    q = sum(TISSUE[t][0] for t in SOMATIC)
    v = sum(TISSUE[t][1] for t in SOMATIC)
    return (flow_percent, flow_percent * v / q)


def group_times(bp3d_targets):
    """T_g for the BP3D flow groups (make_flow_groups.py)."""
    T = {}
    for g, share in bp3d_targets.items():
        base = g[:-2] if g[-2:] in (" L", " R") else g
        if base == "brain":
            T[g] = mtt(["brain"])
        elif base == "thyroid":
            T[g] = mtt(["thyroid"])
        elif base in ("kidney",):
            T[g] = mtt(["kidneys", "adrenals"])
        elif base == "liver arterial":
            T[g] = mtt(["liver"])
        elif base in ("small intestine", "large intestine", "spleen",
                      "pancreas", "stomach/oesophagus", "coronary"):
            T[g] = mtt([base])
        elif base == "gonads/bladder":
            T[g] = mtt(["gonads", "urinary bladder"])
        elif base == "thorax wall":
            # somatic part + bronchial flow (split like the target)
            bron = TISSUE["bronchial"][0] / 2
            T[g] = mtt([], [somatic_part(100 * share - bron),
                            (bron, TISSUE["bronchial"][1] / 2)])
        else:                               # somatic groups
            T[g] = mtt(SOMATIC)
    T["liver"] = mtt(["liver"])            # all liver transitions
    return T


OLD_GROUPS = {9: "head", 40: "kidneys", 36: "liver", 39: "intestine",
              30: "spleen", 24: "chest and back"}


def old_group_times(bp3d_targets):
    """T for the organs of the 95-vessel model: mixes as in old95_icrp89."""
    s = lambda gs: sum(100 * bp3d_targets[g] for g in gs)
    head_som = s(["head rest L", "head rest R"])
    wall = s(["thorax wall L", "thorax wall R", "abdominal wall L",
              "abdominal wall R"]) - TISSUE["bronchial"][0]
    T = {"head": mtt(["brain", "thyroid"], [somatic_part(head_som)]),
         "kidneys": mtt(["kidneys", "adrenals"]),
         "liver": mtt(["liver"]),
         "intestine": mtt(["small intestine", "large intestine",
                           "stomach/oesophagus", "pancreas"]),
         "spleen": mtt(["spleen"]),
         "chest and back": mtt(["coronary", "bronchial"],
                               [somatic_part(wall)]),
         "somatic": mtt(SOMATIC),
         "pelvis": mtt(["gonads", "urinary bladder"],
                       [somatic_part(s(["pelvis L", "pelvis R"]))])}
    return T


class Graph:
    def __init__(self, vessel_csv, transitions_csv):
        self.kinds, self.starts, self.ends = {}, {}, {}
        for r in csv.reader(open(vessel_csv)):
            if r and r[0].strip() and r[0].strip().isdigit():
                v = int(r[0])
                self.kinds[v] = int(r[1])
                self.starts[v] = tuple(float(x) for x in r[2:5])
                self.ends[v] = tuple(float(x) for x in r[5:8])
        self.length = {v: math.dist(self.starts[v], self.ends[v])
                       for v in self.kinds}
        self.succ = mt.successors(self.starts, self.ends)
        p = defaultdict(dict)
        for r in csv.DictReader(open(transitions_csv)):
            p[int(r["from_id"])][int(r["to_id"])] = float(r["probability"])
        self.prob = {v: ([p[v][w] for w in n] if v in p
                         else [1.0] + [0.0] * (len(n) - 1))
                     for v, n in self.succ.items()}
        self.pi = mt.stationary(self.succ, self.prob)


def calibrate(g, heart, left, systemic_art, systemic_ven, pulm_art,
              pulm_ven, groups, T, weights=None, t_floor=0.5,
              t_floor_lung=0.75, lung_group="lung", diam=None, beta=1.0,
              threshold=None):
    """Returns times per vessel and a report. groups: Kind-2 id -> group;
    weights: id -> S_v (diameter part), None = same time in a group.
    diam: id -> diameter (cm) of the explicit vessels; None = one velocity
    per vessel type. With diameters the velocity in a compartment is
    v = c * d**beta (Murray: beta = gamma - 2), c such that the compartment
    keeps its ICRP time; v_A / v_V in the report are then the flow-weighted
    mean velocities (sum pi L / T).
    threshold: (d_A, d_V) -> v = c * min(1, d / d_k)**beta: constant velocity
    above the threshold diameter, Murray scaling below it."""
    pi = {v: g.pi[v] / g.pi[left] for v in g.pi}       # per circulation
    lsum = lambda vs: sum(pi[v] * g.length[v] for v in vs)
    v_A = lsum(systemic_art) / T_ART
    v_V = lsum(systemic_ven) / T_VEN
    times = {}
    c_A = c_V = None
    if diam is None:
        for v in systemic_art | pulm_art:
            times[v] = g.length[v] / v_A
        for v in systemic_ven | pulm_ven:
            times[v] = g.length[v] / v_V
    else:
        d_kA, d_kV = threshold if threshold else (None, None)
        shape = lambda d, dk: (d ** beta if dk is None
                               else min(1.0, d / dk) ** beta)
        wsum = lambda vs, dk: sum(pi[v] * g.length[v] / shape(diam[v], dk)
                                  for v in vs)
        c_A = wsum(systemic_art, d_kA) / T_ART
        c_V = wsum(systemic_ven, d_kV) / T_VEN
        for v in systemic_art | pulm_art:
            times[v] = g.length[v] / (c_A * shape(diam[v], d_kA))
        for v in systemic_ven | pulm_ven:
            times[v] = g.length[v] / (c_V * shape(diam[v], d_kV))
    n_heart = sum(pi[v] for v in heart)
    heart_time = T_HEART / n_heart
    pulm_explicit = sum(pi[v] * times[v] for v in pulm_art | pulm_ven)
    T = dict(T)
    T[lung_group] = (T_PULM - pulm_explicit) / sum(
        pi[v] for v, gg in groups.items() if gg == lung_group)
    report = {"v_A": v_A, "v_V": v_V, "c_A": c_A, "c_V": c_V, "beta": beta,
              "threshold": threshold,
              "heart_time": heart_time,
              "heart_segments_per_circulation": n_heart,
              "pulmonary_explicit_s": pulm_explicit, "groups": {}}
    by_group = defaultdict(list)
    for v, gg in groups.items():
        by_group[gg].append(v)
    for gg, vs in sorted(by_group.items()):
        floor = t_floor_lung if gg == lung_group else t_floor
        q = sum(pi[v] for v in vs)
        if weights is None:
            for v in vs:
                times[v] = T[gg]
            k = None
        else:
            ws = sum(pi[v] * weights[v] for v in vs) / q
            k = max(T[gg] - floor, 0.0) / ws if ws > 0 else 0.0
            for v in vs:
                times[v] = floor + k * weights[v]
        report["groups"][gg] = {"T_target": T[gg], "k": k,
                                "flow_per_circulation": q,
                                "n": len(vs)}
    # compartment check
    comp = defaultdict(float)
    for v, t in times.items():
        c = ("art" if v in systemic_art else "ven" if v in systemic_ven
             else "pulm" if v in pulm_art | pulm_ven
             else "lung" if groups.get(v) == lung_group else "organs")
        comp[c] += pi[v] * t
    comp["heart"] = n_heart * heart_time
    report["compartments_s"] = dict(comp)
    report["total_s"] = sum(comp.values())
    return times, report


def write_times(times, path, note):
    with open(path, "w") as f:
        f.write(f"# icrp_times.py: {note}\n")
        f.write("id,transit_time_s\n")
        for v in sorted(times):
            f.write(f"{v},{times[v]:.6g}\n")


def bp3d(a):
    """Transit times of all BP3D vessels and the calibration report."""
    root = os.path.join(HERE, "..", "..", "models", "bp3d")
    meta_csv = os.path.join(root, "vessels_closed_meta.csv")
    vessels = os.path.join(root, "vessels_closed.csv")
    g = Graph(vessels, a.transitions)
    meta = {int(r["ID"]): r for r in csv.DictReader(open(meta_csv))}
    heart = {v for v, m in meta.items() if m["origin"] == "heart"}
    if a.left is None:
        a.left, = (v for v in heart if meta[v]["label"].startswith("left heart"))
    circ = lambda v: meta[v]["circuit"]
    explicit = {v for v in g.kinds if g.kinds[v] != 2 and v not in heart}
    s_art = {v for v in explicit if g.kinds[v] == 0 and circ(v) == "systemic"}
    s_ven = {v for v in explicit if g.kinds[v] == 1
             and circ(v) in ("systemic", "portal")}
    p_art = {v for v in explicit if g.kinds[v] == 0 and circ(v) != "systemic"}
    p_ven = {v for v in explicit if g.kinds[v] == 1
             and circ(v) not in ("systemic", "portal")}
    targets = mt.read_targets(os.path.join(root, "flow_icrp89_targets.csv"))
    first = mt.read_groups(os.path.join(root, "flow_icrp89_groups.csv"))
    groups = {}
    for v, m in meta.items():
        if m["origin"] != "capillary":
            continue
        region = m["label"].split(":")[-1].strip()
        if region == "lung":
            groups[v] = "lung"
        elif region == "liver":
            groups[v] = "liver"
        else:
            groups[v] = first[v]
    T = group_times(targets)
    beta = a.gamma - 2.0 if a.beta is None else a.beta
    diam = threshold = None
    if a.velocity in ("diameter", "threshold"):
        diam = {v: float(meta[v]["diameter_cm"]) for v in explicit}
    if a.velocity == "threshold":
        # threshold diameter where the plateau velocity of the uniform calibration meets
        # the Murray line through the capillary anchor (v_cap at d_cap)
        _, r_u = calibrate(g, heart, a.left, s_art, s_ven, p_art, p_ven,
                           groups, T)
        threshold = tuple(a.d_c * (r_u[k] / a.v_cap) ** (1.0 / beta)
                          for k in ("v_A", "v_V"))
    # diameter weights with the model velocities (two passes: velocities
    # first). The missing tree below a transition continues the velocity
    # law of the explicit vessels: v0 = velocity at the entry/exit diameter.
    _, rep0 = calibrate(g, heart, a.left, s_art, s_ven, p_art, p_ven,
                        groups, T, diam=diam, beta=beta, threshold=threshold)
    if diam is None:
        speed = lambda k, d: rep0["v_A"] if k == 0 else rep0["v_V"]
    elif threshold is None:
        speed = lambda k, d: (rep0["c_A"] if k == 0 else rep0["c_V"]) \
            * d ** beta
    else:
        speed = lambda k, d: (rep0["c_A"] if k == 0 else rep0["c_V"]) \
            * min(1.0, d / threshold[0 if k == 0 else 1]) ** beta
    geo = k2.kind2_geometry(g.kinds, g.starts, g.ends, meta)
    w = {}
    for v in groups:
        d_in, d_out = k2.entry_exit(geo[v])
        w[v] = (k2.side_time(d_in, speed(geo[v]["k_in"], d_in), a.gamma,
                             a.alpha, 1.0, a.d_c)
                + k2.side_time(d_out, speed(geo[v]["k_out"], d_out),
                               a.gamma, a.alpha, 1.0, a.d_c))
    times, rep = calibrate(g, heart, a.left, s_art, s_ven, p_art, p_ven,
                           groups, T, weights=w, diam=diam, beta=beta,
                           threshold=threshold)
    return times, rep


def old95(a):
    """Transit times of all vessels of the 95-vessel model and the calibration report."""
    data = os.path.join(HERE, "..", "..", "models", "old95")
    g = Graph(os.path.join(data, "95_vasculature.csv"), a.transitions)
    heart = {2, 58}
    lung = 61

    def walk(start, stop):
        """Vessels reachable from start before stop or the heart."""
        seen, todo = set(), list(g.succ[start])
        while todo:
            v = todo.pop()
            if v in seen or v == stop or v in heart:
                continue
            seen.add(v)
            todo += g.succ[v]
        return seen
    p_art = walk(58, lung) - {lung}
    p_ven = walk(lung, 2) - {lung}
    explicit = {v for v in g.kinds if g.kinds[v] != 2 and v not in heart}
    s_art = {v for v in explicit if g.kinds[v] == 0} - p_art
    s_ven = {v for v in explicit if g.kinds[v] == 1} - p_ven
    root = os.path.join(HERE, "..", "..", "models", "bp3d")
    targets = mt.read_targets(os.path.join(root, "flow_icrp89_targets.csv"))
    T = old_group_times(targets)
    groups = {lung: "lung"}
    for v in g.kinds:
        if g.kinds[v] == 2 and v not in heart and v != lung:
            groups[v] = OLD_GROUPS.get(v, "somatic")
    for v in (47, 51):
        groups[v] = "pelvis"
    return calibrate(g, heart, 2, s_art, s_ven, p_art, p_ven, groups, T)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("model", choices=["bp3d", "old95"])
    ap.add_argument("transitions")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--report")
    ap.add_argument("--left", type=int, default=None,
                    help="vessel ID of the left heart pump (default: from "
                         "the meta label 'left heart')")
    ap.add_argument("--gamma", type=float, default=3.0)
    ap.add_argument("--alpha", type=float, default=1.0)
    ap.add_argument("--d-c", type=float, default=0.001)
    ap.add_argument("--variant", choices=["icrp", "monahan"], default="icrp",
                    help="monahan: sensitivity run, organ transit of brain, "
                         "kidneys and intestine set to the midpoints of the "
                         "CEUS ranges of Monahan et al. 2024")
    ap.add_argument("--velocity",
                    choices=["uniform", "diameter", "threshold", "knee"],
                    default="uniform",
                    help="BP3D only: one velocity per compartment (uniform),"
                         " v = c * d^beta within each compartment (diameter),"
                         " or constant above a threshold diameter and "
                         "c * d^beta below it (threshold; 'knee' = old name)")
    ap.add_argument("--v-cap", type=float, default=0.15,
                    help="capillary velocity (cm/s) at --d-c for the threshold "
                         "(1-2 mm/s, Butti et al. 1975)")
    ap.add_argument("--beta", type=float,
                    help="velocity exponent (default gamma - 2, Murray)")
    ap.add_argument("--stream-factor", type=float, default=STREAM_FACTOR,
                    help="mean velocity factor of the MEHLISSA streams; all "
                         "times are multiplied by it so that the particles "
                         "(not the base velocity) meet the ICRP times; "
                         "1 = no correction")
    a = ap.parse_args(argv)
    if a.velocity == "knee":
        a.velocity = "threshold"
    if a.variant == "monahan":
        # volume share that gives the measured mean transit time
        for tissue, t in MONAHAN.items():
            q = TISSUE[tissue][0]
            TISSUE[tissue] = (q, q * t / T_TOTAL)
    if a.model == "old95" and a.velocity != "uniform":
        ap.error("the 95-vessel model has no diameters")
    times, rep = bp3d(a) if a.model == "bp3d" else old95(a)
    # The base velocity in MEHLISSA is L / t; the particles move with the
    # velocity factor of their stream (mean f). Times f * t make the
    # particles need t on average.
    f = a.stream_factor
    times = {v: t * f for v, t in times.items()}
    rep["stream_factor"] = f
    rep["heart_time_config"] = rep["heart_time"] * f
    note = (f"variant {a.variant}, model {a.model}, transitions "
            f"{os.path.basename(a.transitions)}, gamma {a.gamma}, alpha "
            f"{a.alpha}, velocity {a.velocity}"
            + (f" (beta {rep['beta']:.3g})" if a.velocity != "uniform"
               else "")
            + (f", threshold {rep['threshold'][0]:.3g}/{rep['threshold'][1]:.3g} cm"
               if rep.get("threshold") else "")
            + f", stream factor {f:.4f}; heartTransitTime "
            f"{rep['heart_time_config']:.4g}")
    write_times(times, a.output, note)
    if a.report:
        json.dump(rep, open(a.report, "w"), indent=1)
    print(f"v_A {rep['v_A']:.2f} cm/s, v_V {rep['v_V']:.2f} cm/s (mean), "
          f"heart {rep['heart_time']:.3f} s/segment (config "
          f"{rep['heart_time_config']:.3f}), total {rep['total_s']:.2f} s "
          f"(target {T_TOTAL:.2f})")
    for c, t in sorted(rep["compartments_s"].items()):
        print(f"  {c:7s} {t:6.2f} s")
    for gg, r in rep["groups"].items():
        k = "-" if r["k"] is None else f"{r['k']:.3g}"
        print(f"  {gg:20s} T {r['T_target']:6.2f} s  k {k:>8s}  n {r['n']}")


if __name__ == "__main__":
    main()
