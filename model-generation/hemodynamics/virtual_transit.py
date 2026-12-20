#!/usr/bin/env python3
"""Virtual indicator transit times through organs of the BP3D model, for the
calibration of the capillary transit times (make_kind2_times.py).

The measurements are reproduced as closely as their definitions allow:

  * Monahan et al. 2024 (Ultrasound Q 40:e00687), contrast-enhanced
    ultrasound, time-intensity curves in an inflow and an outflow vessel:
      brain       internal carotid artery -> internal jugular vein (right)
      intestine   superior mesenteric artery -> portal vein
      kidney      renal artery -> renal vein
      lung        right heart -> left heart
    The transit time enters their blood volume estimate (central volume
    principle), so it is compared with the MEAN transit time of the model.
    Their exact time points (inflection point algorithm) are not given;
    first arrival (P5) and median are reported as well.
  * Skrok et al. 2012 (Radiology 263:678): pulmonary transit time as the
    difference of the peak times in the right and left ventricle (MRI).
    Compared with the right pump -> left pump transit of the model (pump
    entry to pump entry: right ventricle, lungs, left atrium inflow).

Method: Monte Carlo walk with the transition probabilities, from the entry
of the most upstream segment of the inflow vessel to the first entry into
the outflow vessel. A particle keeps one of the 21 stream velocity factors
(86-100 %, BloodVessel::stream_definition) as in MEHLISSA; the per-second
random velocity offset (mean zero) is neglected. The time of a path is
  E + lam * S + n_cap * t_cap
divided by the stream factor, with E the explicit vessels and heart, S the
sum of the lam-free parts of the capillary transitions on the path and
n_cap their number, so the transit for any lam and t_cap follows from one
walk per (gamma, alpha, d_c).
"""
import argparse
import csv
import json
import math
import os
import random
import statistics
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_kind2_times as k2  # noqa: E402
import make_transit_times as mtt  # noqa: E402

STREAM_FACTORS = [1.00] + [0.99] * 8 + [0.86] * 12

# measured values: (low, high, kind of value, source)
MEASURED = {
    "brain": dict(inflow=["FJ1682"], outflow=["FJ3585"], lo=4.2, hi=12.5,
                  stat="mean", src="Monahan 2024, ICA->IJV, range n=15"),
    "intestine": dict(inflow=["FJ1928", "FJ2011"], outflow=["FJ3102", "FJ3122"],
                      lo=2.6, hi=10.9, stat="mean",
                      src="Monahan 2024, SMA->portal vein, range n=14"),
    "kidney R": dict(inflow=["FJ2038"], outflow=["FJ3577", "FJ3578"],
                     lo=2.2, hi=9.0, stat="mean",
                     src="Monahan 2024, renal a.->renal v., range n=8"),
    "kidney L": dict(inflow=["FJ2046"], outflow=["FJ3477", "FJ3478"],
                     lo=2.2, hi=9.0, stat="mean",
                     src="Monahan 2024, renal a.->renal v., range n=8"),
    "lung (CEUS)": dict(inflow="rightHeart", outflow="leftHeart", lo=2.6,
                        hi=9.5, stat="mean",
                        src="Monahan 2024, right->left heart, range n=16"),
    "lung (MRI)": dict(inflow="rightHeart", outflow="leftHeart", lo=5.7,
                       hi=7.1, target=6.4, stat="mode",
                       src="Skrok 2012, RV->LV peak, median (IQR) n=18"),
}


def read_cfg(path):
    """option = value lines of a config as dict (comments removed)."""
    cfg = {}
    for line in open(path):
        line = line.split("#")[0].strip()
        if "=" in line:
            k, v = (x.strip() for x in line.split("=", 1))
            cfg[k] = v
    return cfg


class Network:
    def __init__(self, cfg_path):
        cfg = read_cfg(cfg_path)
        base = os.path.join(HERE, "..", "..", "simulator", "run")
        rel = lambda p: os.path.normpath(os.path.join(base, p))
        self.vessel_csv = rel(cfg["networkFile"])
        self.meta_csv = self.vessel_csv.replace(".csv", "_meta.csv")
        kinds, starts, ends, meta = k2.read(self.vessel_csv, self.meta_csv)
        self.kinds, self.meta = kinds, meta
        self.length = {v: math.dist(starts[v], ends[v]) for v in kinds}
        by_start = defaultdict(list)
        for v in sorted(starts):
            by_start[starts[v]].append(v)
        self.succ = {v: by_start.get(ends[v], []) for v in kinds}
        self.prob = {}
        for r in csv.DictReader(open(rel(cfg["transitionsFile"]))):
            self.prob.setdefault(int(r["from_id"]), {})[int(r["to_id"])] = \
                float(r["probability"])
        self.heart = {int(x) for x in cfg["heartVessels"].split(",")}
        self.heart_time = float(cfg["heartTransitTime"])
        self.left, self.right = int(cfg["leftHeart"]), int(cfg["rightHeart"])
        self.geo = k2.kind2_geometry(kinds, starts, ends, meta)
        self.cum = {}
        for v, nx in self.succ.items():
            if len(nx) > 1:
                p = self.prob[v]
                acc, c = 0.0, []
                for w in nx:
                    acc += p[w]
                    c.append(acc)
                self.cum[v] = (nx, c)
        self.etimes = None
        self.model = None
        self.transitions_csv = rel(cfg["transitionsFile"])
        self.pred = defaultdict(list)
        for v, nx in self.succ.items():
            for w in nx:
                self.pred[w].append(v)

    def files(self, names):
        return {v for v, m in self.meta.items() if m["bp3d_file"] in names}

    def entry(self, ids):
        """Most upstream segments of a vessel (no predecessor in the set)."""
        return sorted(v for v in ids if not any(p in ids for p in self.pred[v]))

    def use_law(self, law):
        """Explicit vessel times and transitions from a velocity law
        (make_transit_times.VelocityLaw) instead of the type constants."""
        self.model = mtt.Model(self.vessel_csv, self.meta_csv,
                               self.transitions_csv, sorted(self.heart),
                               self.left)
        self.model.law = law
        self.etimes = self.model.explicit_times()

    def kind2_parts(self, gamma, alpha, d_c):
        """lam-free time part S_v (lam = 1, t_cap = 0) of every transition."""
        if self.model is not None:
            return self.model.kind2_parts(gamma, alpha, d_c)
        rows = k2.times(self.geo, gamma, alpha, 1.0, d_c, 0.0)
        return {r["id"]: r["transit_time_s"] for r in rows}

    def explicit_time(self, v):
        """Time to cross a vessel that is not a capillary transition."""
        if v in self.heart:
            return self.heart_time
        if self.etimes is not None:
            return self.etimes.get(v, 0.0)
        k = self.kinds[v]
        if k == 2:
            return 0.0
        return self.length[v] / k2.SPEED[k]

    def walk(self, src, dst, parts, n, rng, max_steps=5000, stop_at_heart=True):
        """Returns list of (E, S, n_cap, f) for n particles; lost = paths
        that reach a heart vessel before dst."""
        out, lost = [], 0
        for _ in range(n):
            v = rng.choice(src)
            f = rng.choice(STREAM_FACTORS)
            E = S = 0.0
            ncap = 0
            ok = False
            for _ in range(max_steps):
                E += self.explicit_time(v)
                if v in parts:
                    S += parts[v]
                    ncap += 1
                if v in self.cum:
                    nx, c = self.cum[v]
                    x = rng.random()
                    w = nx[-1]
                    for cand, cc in zip(nx, c):
                        if x < cc:
                            w = cand
                            break
                else:
                    w = self.succ[v][0]
                if w in dst:
                    ok = True
                    break
                if stop_at_heart and w in self.heart and w not in dst:
                    break
                v = w
            if ok:
                out.append((E, S, ncap, f))
            else:
                lost += 1
        return out, lost


def stats(times):
    """Mean, median, P5, P95 and mode of transit times."""
    times = sorted(times)
    q = statistics.quantiles(times, n=20)
    # mode from a 0.25-s histogram, smoothed over 5 bins
    h = defaultdict(int)
    for t in times:
        h[int(t / 0.25)] += 1
    sm = {b: sum(h.get(b + k, 0) for k in range(-2, 3)) for b in h}
    mode = (max(sm, key=sm.get) + 0.5) * 0.25
    return dict(mean=statistics.mean(times), median=statistics.median(times),
                p5=q[0], p95=q[-1], mode=mode)


def transit(paths, lam, t_cap, t_cap_lung=None, lung=False):
    tc = t_cap_lung if (lung and t_cap_lung is not None) else t_cap
    return [(E + lam * S + n * tc) / f for E, S, n, f in paths]


def lam_interval(paths, stat, lo, hi, t_cap, t_cap_lung, lung):
    """lam range for which the statistic lies in [lo, hi] (bisection; the
    statistic grows with lam)."""
    def g(lam):
        return stats(transit(paths, lam, t_cap, t_cap_lung, lung))[stat]

    def solve(target):
        if g(0.0) > target:
            return 0.0 if target == lo else None
        a, b = 0.0, 1.0
        while g(b) < target:
            b *= 2
            if b > 1e4:
                return math.inf
        for _ in range(40):
            m = (a + b) / 2
            a, b = (m, b) if g(m) < target else (a, m)
        return (a + b) / 2
    return solve(lo), solve(hi)


def check_times(net, a):
    """Organ transits for a complete transit time file (no free lam)."""
    t = {int(r["id"]): float(r["transit_time_s"]) for r in csv.DictReader(
        line for line in open(a.times) if not line.startswith("#"))}
    if a.heart_time:
        net.heart_time = a.heart_time
    net.etimes = {v: x for v, x in t.items() if net.kinds[v] != 2}
    parts = {v: x for v, x in t.items() if net.kinds[v] == 2}
    out = {}
    for organ, m in MEASURED.items():
        lung = organ.startswith("lung")
        src, dst = (([net.right], {net.left}) if lung else
                    (net.entry(net.files(m["inflow"])), net.files(m["outflow"])))
        paths, lost = net.walk(src, dst, parts, a.n, random.Random(a.seed),
                               stop_at_heart=not lung)
        s = stats(transit(paths, 1.0, 0.0))
        out[organ] = dict(s, measured=[m["lo"], m["hi"]], stat=m["stat"],
                          reached=len(paths))
        flag = "ok" if m["lo"] <= s[m["stat"]] <= m["hi"] else "OUTSIDE"
        print(f"{organ:12s} {m['stat']} {s[m['stat']]:5.2f} s  (P5 "
              f"{s['p5']:.1f}, median {s['median']:.1f})  measured "
              f"{m['lo']}-{m['hi']} s  {flag}")
    if a.output:
        json.dump(out, open(a.output, "w"), indent=1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("config", help="MEHLISSA config of the BP3D model")
    ap.add_argument("--gamma", type=float, nargs="+", default=[3.0])
    ap.add_argument("--alpha", type=float, nargs="+", default=[1.0])
    ap.add_argument("--d-c", type=float, default=0.001)
    ap.add_argument("--t-cap", type=float, nargs="+", default=[1.0])
    ap.add_argument("--t-cap-lung", type=float, default=None)
    ap.add_argument("-n", type=int, default=20000, help="particles per organ")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("-o", "--output", help="JSON with all results")
    ap.add_argument("--velocity", choices=["type", "literature"],
                    default="literature",
                    help="type = MEHLISSA constants 10/3.7 cm/s")
    ap.add_argument("--v-art", type=float, default=14.0)
    ap.add_argument("--v-ven", type=float, default=23.0)
    ap.add_argument("--v-cap", type=float, default=0.15)
    ap.add_argument("--d-cap", type=float, default=0.001)
    ap.add_argument("--times", help="check mode: transit time file of all "
                    "vessels (icrp_times.py); no calibration")
    ap.add_argument("--heart-time", type=float,
                    help="heart segment time for --times")
    a = ap.parse_args(argv)
    net = Network(a.config)
    if a.times:
        return check_times(net, a)
    results = []
    for gamma in a.gamma:
        if a.velocity == "literature":
            net.use_law(mtt.VelocityLaw(a.v_art, a.v_ven, a.v_cap, a.d_cap,
                                        gamma))
        for alpha in a.alpha:
            parts = net.kind2_parts(gamma, alpha, a.d_c)
            for organ, m in MEASURED.items():
                if m["inflow"] == "rightHeart":
                    src, dst = [net.right], {net.left}
                else:
                    src = net.entry(net.files(m["inflow"]))
                    dst = net.files(m["outflow"])
                rng = random.Random(a.seed)
                lung = organ.startswith("lung")
                # the lung path runs through heart vessels (left atrium)
                paths, lost = net.walk(src, dst, parts, a.n, rng,
                                       stop_at_heart=not lung)
                for t_cap in a.t_cap:
                    lo, hi = lam_interval(paths, m["stat"], m["lo"], m["hi"],
                                          t_cap, a.t_cap_lung, lung)
                    s0 = stats(transit(paths, 0.0, t_cap, a.t_cap_lung, lung))
                    res = dict(organ=organ, gamma=gamma, alpha=alpha,
                               d_c=a.d_c, t_cap=t_cap,
                               t_cap_lung=a.t_cap_lung, stat=m["stat"],
                               measured=[m["lo"], m["hi"]], source=m["src"],
                               reached=len(paths), lost=lost,
                               ncap_mean=statistics.mean(p[2] for p in paths),
                               lam_lo=lo, lam_hi=hi, at_lam0=s0)
                    results.append(res)
                    fmt = lambda x: "-" if x is None else f"{x:.3g}"
                    print(f"g={gamma} a={alpha} tcap={t_cap} {organ:12s} "
                          f"reached {len(paths)}/{a.n} "
                          f"caps {res['ncap_mean']:.2f}  {m['stat']} at lam=0 "
                          f"{s0[m['stat']]:.2f} s  -> lam in "
                          f"[{fmt(lo)}, {fmt(hi)}]")
    if a.output:
        json.dump(results, open(a.output, "w"), indent=1)


if __name__ == "__main__":
    main()
