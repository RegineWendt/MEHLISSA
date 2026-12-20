#!/usr/bin/env python3
"""Diameter-dependent transit times for the capillary transitions (Kind 2).

A capillary transition of the closed BP3D model stands for the part of the
vascular tree that BodyParts3D does not contain: the small arteries and
arterioles below the last segmented artery (entry diameter d_in), the
capillaries, and the venules and small veins up to the first segmented vein
(exit diameter d_out). Its geometric length is an artefact of where the
segmentation stops and is not used.

Model of the missing tree (symmetric bifurcations):
  * junction exponent gamma (Murray: gamma = 3): flow per vessel Q ~ d^gamma,
    so the diameter shrinks by 2^(-1/gamma) per generation and the mean
    velocity is v(d) = v0 * (d / d0)^(gamma - 2), anchored at the velocity
    v0 of the segmented vessel of diameter d0 (model velocity of its kind,
    10 cm/s artery, 3.7 cm/s vein);
  * segment length L(d) = lam * d^alpha (alpha = 1: geometric similarity);
  * one generation takes tau(d) = L(d) / v(d); the number of generations
    between d and d - dd is (gamma / ln 2) * dd / d.

Time of one side, from the first generation below d0 (d1 = d0 * 2^(-1/gamma))
down to the arteriole/venule diameter d_c:

  T(d0, v0) = (gamma / ln 2) * integral_{d_c}^{d1} tau(d) / d dd
            = gamma * lam * d0^(gamma-2) / (v0 ln 2) * (d1^e - d_c^e) / e,
  e = alpha - gamma + 2   (e = 0: logarithm instead of the power).

Transit time of the transition: t = T_in(d_in) + t_cap + T_out(d_out).
t_cap is the capillary passage itself.

Entry and exit diameters. Entry: if the feeding vessel ends at the node (no
vessel of the same kind continues there), d_in is its diameter. If the
transition leaves the side of a continuing vessel, the branch is smaller
than the parent: d_in = min(feeding, receiving) as in make_transitions.py.
The exit side is handled the same way. Vessels without diameter (bridges,
gap fills) are skipped upstream/downstream to the next measured vessel.

Side transitions (SIDE_RULE = "end-median", default since 18.12.2026,
Regine): min(feeding, receiving) gave a transition that leaves the side of a
trunk the trunk's diameter (femoral artery -> femoral vein: about 1 cm), so
that one capillary bed drew up to half of its group's flow and got a long
time. A side transition now gets the median diameter of the end
transitions (feeding artery ends at the node) of the same region, on the
side where it branches off, and its exit diameter is capped at the same
value (the bed is an end-artery-sized bed on both sides; otherwise a side
bed draining into the start of a large vein got a long venous time).
SIDE_RULE = "min" restores the old rule.

All parameters are command line options; the defaults are a starting point
for the calibration in model-generation/hemodynamics/virtual_transit.py, not results.

Output: id,transit_time_s,... read by MEHLISSA (--transitTimeFile).
"""
import argparse
import csv
import math
import statistics
import sys
from collections import defaultdict

SPEED = {0: 10.0, 1: 3.7}       # cm/s, BloodCircuit::GetSpeedClassOfBloodVesselType


def side_time(d0, v0, gamma, alpha, lam, d_c):
    """Time through the missing generations between d0 and d_c (s)."""
    d1 = d0 * 2 ** (-1.0 / gamma)
    if d1 <= d_c:
        return 0.0
    e = alpha - gamma + 2.0
    pre = gamma * lam * d0 ** (gamma - 2.0) / (v0 * math.log(2.0))
    if abs(e) < 1e-12:
        return pre * math.log(d1 / d_c)
    return pre * (d1 ** e - d_c ** e) / e


def side_time_law(d0, vel, gamma, alpha, lam, d_c, steps=400):
    """Like side_time, but with a velocity law vel(d) (cm/s) instead of the
    Murray scaling anchored at d0: numerical integration over the
    generations between d1 = d0 * 2^(-1/gamma) and d_c (log-spaced)."""
    d1 = d0 * 2 ** (-1.0 / gamma)
    if d1 <= d_c:
        return 0.0
    a, b = math.log(d_c), math.log(d1)
    h = (b - a) / steps
    total = 0.0
    for i in range(steps + 1):
        d = math.exp(a + i * h)
        w = 0.5 if i in (0, steps) else 1.0
        # generations per d ln d: gamma / ln 2; time per generation L/v
        total += w * lam * d ** alpha / vel(d)
    return gamma / math.log(2.0) * total * h


def read(vessel_csv, meta_csv):
    """Kind, start and end point of every vessel, and the meta rows."""
    kinds, starts, ends = {}, {}, {}
    for row in csv.reader(open(vessel_csv)):
        if not row or not row[0].strip():
            continue
        v = int(row[0])
        kinds[v] = int(row[1])
        starts[v] = tuple(float(x) for x in row[2:5])
        ends[v] = tuple(float(x) for x in row[5:8])
    meta = {int(r["ID"]): r for r in csv.DictReader(open(meta_csv))}
    return kinds, starts, ends, meta


def diameter(meta, v):
    d = meta[v].get("diameter_cm", "").strip()
    return float(d) if d else None


SIDE_RULE = "end-median"


def region_of(label):
    return label.split(":")[-1].strip()


def kind2_geometry(kinds, starts, ends, meta):
    """Entry/exit diameter, mode and vessel kind for every capillary
    transition (meta origin 'capillary')."""
    by_start, by_end = defaultdict(list), defaultdict(list)
    for v in starts:
        by_start[starts[v]].append(v)
        by_end[ends[v]].append(v)

    def measured(v, step, depth=0):
        # follow vessels without diameter (bridges, gap fills) to the next
        # measured one; step gives the neighbours in the wanted direction
        d = diameter(meta, v)
        if d is not None or depth > 10:
            return d
        ds = [measured(w, step, depth + 1) for w in step(v)
              if kinds[w] == kinds[v]]
        ds = [x for x in ds if x is not None]
        return max(ds) if ds else None

    out = {}
    for v in sorted(kinds):
        if meta[v].get("origin") != "capillary":
            continue
        feed = [w for w in by_end[starts[v]] if kinds[w] != 2]
        recv = [w for w in by_start[ends[v]] if kinds[w] != 2]
        if not feed or not recv:
            raise ValueError(f"transition {v}: no feeding or receiving vessel")
        d_feed = [measured(w, lambda x: by_end[starts[x]]) for w in feed]
        d_recv = [measured(w, lambda x: by_start[ends[x]]) for w in recv]
        d_feed = max([d for d in d_feed if d is not None], default=None)
        d_recv = max([d for d in d_recv if d is not None], default=None)
        k_in, k_out = kinds[feed[0]], kinds[recv[0]]
        # does the feeding vessel continue at the node (side branch)?
        side_in = any(kinds[w] == k_in for w in by_start[starts[v]] if w != v)
        # does the receiving vessel already run through the node?
        side_out = any(kinds[w] == k_out for w in by_end[ends[v]] if w != v)
        out[v] = dict(d_feed=d_feed, d_recv=d_recv, k_in=k_in, k_out=k_out,
                      side_in=side_in, side_out=side_out,
                      label=meta[v].get("label", ""))
    # typical diameter of a capillary bed fed by an end artery, per region
    ends_by_region = defaultdict(list)
    for v, g in out.items():
        both = [d for d in (g["d_feed"], g["d_recv"]) if d is not None]
        if not g["side_in"] and both:
            ends_by_region[region_of(g["label"])].append(min(both))
    every = [d for ds in ends_by_region.values() for d in ds]
    for v, g in out.items():
        ds = ends_by_region.get(region_of(g["label"])) or every
        g["d_side"] = statistics.median(ds) if ds else None
    return out


def side_diameters(kinds, starts, ends, meta):
    """Diameter of every side transition (feeding vessel continues at the
    node) under SIDE_RULE; empty for the old rule."""
    if SIDE_RULE == "min":
        return {}
    geo = kind2_geometry(kinds, starts, ends, meta)
    return {v: g["d_side"] for v, g in geo.items()
            if g["side_in"] and g["d_side"] is not None}


def entry_exit(g):
    """Entry and exit diameter from the geometry, see module doc."""
    both = [d for d in (g["d_feed"], g["d_recv"]) if d is not None]
    small = min(both) if both else None
    side = small if SIDE_RULE == "min" else g.get("d_side") or small
    d_in = side if g["side_in"] else (g["d_feed"] or small)
    d_out = side if g["side_out"] else (g["d_recv"] or small)
    if SIDE_RULE != "min" and g["side_in"] and d_out is not None:
        # a side bed has the size of an end-artery bed on both sides
        d_out = min(d_out, side)
    return d_in, d_out


def times(geo, gamma, alpha, lam, d_c, t_cap, t_cap_lung=None):
    """Transit time of every capillary transition: entry side + capillary + exit side."""
    rows = []
    for v, g in sorted(geo.items()):
        d_in, d_out = entry_exit(g)
        if d_in is None or d_out is None:
            raise ValueError(f"transition {v}: no diameter found")
        t_in = side_time(d_in, SPEED[g["k_in"]], gamma, alpha, lam, d_c)
        t_out = side_time(d_out, SPEED[g["k_out"]], gamma, alpha, lam, d_c)
        lung = g["label"].endswith(": lung")
        tc = t_cap_lung if (lung and t_cap_lung is not None) else t_cap
        rows.append(dict(id=v, transit_time_s=t_in + tc + t_out,
                         t_in_s=t_in, t_cap_s=tc, t_out_s=t_out,
                         d_in_cm=d_in, d_out_cm=d_out,
                         side_in=int(g["side_in"]), side_out=int(g["side_out"]),
                         label=g["label"]))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vessels")
    ap.add_argument("meta")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--gamma", type=float, default=3.0,
                    help="junction (Murray) exponent, default 3")
    ap.add_argument("--alpha", type=float, default=1.0,
                    help="length-diameter exponent L = lam d^alpha, default 1")
    ap.add_argument("--lam", type=float, default=10.0,
                    help="length coefficient lam in cm^(1-alpha), default 10")
    ap.add_argument("--d-c", type=float, default=0.001,
                    help="diameter where the tree ends (cm), default 10 um")
    ap.add_argument("--t-cap", type=float, default=1.0,
                    help="capillary passage (s), default 1")
    ap.add_argument("--t-cap-lung", type=float, default=None,
                    help="capillary passage in the lung (s), default t-cap")
    a = ap.parse_args(argv)
    geo = kind2_geometry(*read(a.vessels, a.meta))
    rows = times(geo, a.gamma, a.alpha, a.lam, a.d_c, a.t_cap, a.t_cap_lung)
    with open(a.output, "w", newline="") as f:
        f.write(f"# make_kind2_times.py gamma={a.gamma} alpha={a.alpha} "
                f"lam={a.lam} d_c={a.d_c} t_cap={a.t_cap} "
                f"t_cap_lung={a.t_cap_lung}\n")
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{x:.6g}" if isinstance(x, float) else x)
                        for k, x in r.items()})
    t = [r["transit_time_s"] for r in rows]
    q = statistics.quantiles(t, n=10)
    print(f"{len(rows)} transitions, transit time P10 {q[0]:.2f} s, "
          f"median {statistics.median(t):.2f} s, P90 {q[-1]:.2f} s",
          file=sys.stderr)


if __name__ == "__main__":
    main()
