#!/usr/bin/env python3
"""Transit times of all vessels of the closed BP3D model from the continuity
equation, and of the capillary transitions from the missing vascular tree.

Explicit vessels (arteries, veins, bridges, gap fills):
    Q_v = (pi_v / pi_L) * CO,     v_v = Q_v / (pi d_v^2 / 4),   t_v = L_v / v_v
with pi the stationary flux of the jump chain defined by the transition
probabilities (as in make_transitions.py), pi_L the flux through the left
heart pump (once per circulation) and CO the cardiac output (6.5 l/min,
ICRP Publication 89, adult male reference). No velocity constant per vessel
type is used: the velocity follows from the flow the branching rule assigns
and the BP3D diameter. Vessels without diameter (bridges, gap fills) take the
diameter of the nearest measured vessel of the same kind upstream.
LIMITATION: the BP3D meshes are thinner than literature diameters, which
makes velocities higher than in vivo (see paper, Table II).

Capillary transitions: make_kind2_times.side_time with the entry velocity of
the transition, v_in = Q_k / (pi d_in^2 / 4), and the exit velocity
v_out = Q_k / (pi d_out^2 / 4), Q_k its own flow; below the entry and exit
diameters the velocity follows v ~ d^(gamma - 2) (symmetric Murray tree).

Heart vessels keep their fixed time (MEHLISSA --heartTransitTime) and are
not written.

Output: id,transit_time_s,... for MEHLISSA --transitTimeFile.
"""
import argparse
import csv
import math
import statistics
import sys
from collections import defaultdict

import make_kind2_times as k2
import make_transitions as mt

CARDIAC_OUTPUT_ML_S = 6.5 * 1000 / 60      # ICRP 89, adult male


class VelocityLaw:
    """Mean velocity as a function of diameter (literature mode).

    Large vessels (d >= d_k): constant V (time-averaged mean velocity from
    measurements, separate for arteries and veins; Sherman 1981: Murray's
    law does not hold for the largest vessels). Below d_k the symmetric
    Murray tree gives v = V (d / d_k)^(gamma - 2). d_k is chosen so that the
    velocity at the capillary diameter d_cap equals the measured capillary
    red cell velocity v_cap:
        d_k = d_cap (V / v_cap)^(1 / (gamma - 2)).
    """

    def __init__(self, v_art, v_ven, v_cap, d_cap, gamma):
        self.V = {0: v_art, 1: v_ven}
        self.gamma = gamma
        self.d_k = {k: d_cap * (V / v_cap) ** (1.0 / (gamma - 2.0))
                    for k, V in self.V.items()}

    def __call__(self, d, kind):
        V, dk = self.V[kind], self.d_k[kind]
        return V if d >= dk else V * (d / dk) ** (self.gamma - 2.0)


def read_prob(path, succ):
    """Transition probabilities per vessel in successor order."""
    p = defaultdict(dict)
    for r in csv.DictReader(open(path)):
        p[int(r["from_id"])][int(r["to_id"])] = float(r["probability"])
    prob = {}
    for v, nx in succ.items():
        if len(nx) == 1:
            prob[v] = [1.0]
        else:
            prob[v] = [p[v][w] for w in nx]
    return prob


class Model:
    def __init__(self, vessels, meta, transitions, heart, left):
        self.kinds, self.starts, self.ends, self.meta = k2.read(vessels, meta)
        self.length = {v: math.dist(self.starts[v], self.ends[v])
                       for v in self.kinds}
        self.succ = mt.successors(self.starts, self.ends)
        self.prob = read_prob(transitions, self.succ)
        pi = mt.stationary(self.succ, self.prob)
        self.flow = {v: pi[v] / pi[left] * CARDIAC_OUTPUT_ML_S for v in pi}
        self.heart = set(heart)
        self.geo = k2.kind2_geometry(self.kinds, self.starts, self.ends,
                                     self.meta)
        self.diam = self._diameters()

    def _diameters(self):
        """Diameter of every vessel; vessels without one take the largest
        diameter upstream (bridges, gap fills)."""
        by_end = defaultdict(list)
        for v in self.starts:
            by_end[self.ends[v]].append(v)
        d = {v: k2.diameter(self.meta, v) for v in self.kinds}

        def up(v, depth=0):
            if d[v] is not None or depth > 20:
                return d[v]
            c = [up(w, depth + 1) for w in by_end[self.starts[v]]
                 if self.kinds[w] == self.kinds[v]]
            c = [x for x in c if x is not None]
            return max(c) if c else None
        out = {}
        for v in self.kinds:
            if self.kinds[v] == 2 or v in self.heart:
                continue
            out[v] = up(v)
            if out[v] is None:       # e.g. a bridge at the start of a vein
                nxt = [d[w] for w in self.succ[v] if d[w] is not None]
                out[v] = max(nxt) if nxt else None
        return out

    law = None      # VelocityLaw; None = continuity Q / A

    def velocity(self, v):
        d = self.diam[v]
        if self.law is not None:
            return self.law(d, self.kinds[v])
        return self.flow[v] / (math.pi * d * d / 4)

    def explicit_times(self):
        return {v: self.length[v] / self.velocity(v) for v in self.diam}

    def kind2_parts(self, gamma, alpha, d_c):
        """lam-free part (lam = 1) of every transition time, without t_cap."""
        out = {}
        for v, g in self.geo.items():
            d_in, d_out = k2.entry_exit(g)
            if self.law is not None:
                fin = lambda d, k=g["k_in"]: self.law(d, k)
                fout = lambda d, k=g["k_out"]: self.law(d, k)
                out[v] = (k2.side_time_law(d_in, fin, gamma, alpha, 1.0, d_c)
                          + k2.side_time_law(d_out, fout, gamma, alpha, 1.0,
                                             d_c))
                continue
            q = self.flow[v]
            v_in = q / (math.pi * d_in ** 2 / 4)
            v_out = q / (math.pi * d_out ** 2 / 4)
            out[v] = (k2.side_time(d_in, v_in, gamma, alpha, 1.0, d_c)
                      + k2.side_time(d_out, v_out, gamma, alpha, 1.0, d_c))
        return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vessels")
    ap.add_argument("meta")
    ap.add_argument("transitions")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--heart", required=True,
                    help="comma-separated heart vessel IDs")
    ap.add_argument("--left", type=int, required=True, help="left heart pump")
    ap.add_argument("--gamma", type=float, default=3.0)
    ap.add_argument("--alpha", type=float, default=1.0)
    ap.add_argument("--lam", type=float, required=True)
    ap.add_argument("--d-c", type=float, default=0.001)
    ap.add_argument("--t-cap", type=float, default=1.0)
    ap.add_argument("--t-cap-lung", type=float, default=None)
    ap.add_argument("--velocity", choices=["literature", "continuity"],
                    default="literature")
    ap.add_argument("--v-art", type=float, default=14.0,
                    help="large arteries, cm/s (literature median)")
    ap.add_argument("--v-ven", type=float, default=23.0,
                    help="large veins, cm/s (literature median)")
    ap.add_argument("--v-cap", type=float, default=0.15,
                    help="capillary red cell velocity, cm/s")
    ap.add_argument("--d-cap", type=float, default=0.001,
                    help="capillary diameter for v-cap, cm")
    a = ap.parse_args(argv)
    m = Model(a.vessels, a.meta, a.transitions,
              [int(x) for x in a.heart.split(",")], a.left)
    if a.velocity == "literature":
        m.law = VelocityLaw(a.v_art, a.v_ven, a.v_cap, a.d_cap, a.gamma)
    rows = []
    for v, t in m.explicit_times().items():
        rows.append(dict(id=v, transit_time_s=t, kind=m.kinds[v],
                         diameter_cm=m.diam[v], flow_ml_s=m.flow[v],
                         velocity_cm_s=m.velocity(v)))
    parts = m.kind2_parts(a.gamma, a.alpha, a.d_c)
    for v, s in parts.items():
        lung = m.geo[v]["label"].endswith(": lung")
        tc = a.t_cap_lung if (lung and a.t_cap_lung is not None) else a.t_cap
        rows.append(dict(id=v, transit_time_s=a.lam * s + tc, kind=2,
                         diameter_cm="", flow_ml_s=m.flow[v],
                         velocity_cm_s=""))
    rows.sort(key=lambda r: r["id"])
    with open(a.output, "w", newline="") as f:
        f.write(f"# make_transit_times.py CO={CARDIAC_OUTPUT_ML_S:.4g} ml/s "
                f"gamma={a.gamma} alpha={a.alpha} lam={a.lam} d_c={a.d_c} "
                f"t_cap={a.t_cap} t_cap_lung={a.t_cap_lung}\n")
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{x:.6g}" if isinstance(x, float) else x)
                        for k, x in r.items()})
    vel = [r["velocity_cm_s"] for r in rows if r["kind"] != 2]
    q = statistics.quantiles(vel, n=10)
    print(f"{len(rows)} vessels; velocity P10 {q[0]:.2f}, median "
          f"{statistics.median(vel):.2f}, P90 {q[-1]:.2f} cm/s",
          file=sys.stderr)


if __name__ == "__main__":
    main()
