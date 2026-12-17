#!/usr/bin/env python3
"""Bolus arrival at selected vessels of the BP3D model (virtual
indicator-dilution curves), to compare velocity laws.

All particles start together in the aorta ascendens. Every entry of a
particle into a vessel of a site (one BP3D mesh) is read from the event log
of MEHLISSA (--flowLog P --flowLogEvents ids -> P_events.csv; positions
sampled once per second would miss fast passages through short vessels).
Per site: the arrival curve (entries of particles into the site per second,
counting each particle once per passage, like an indicator-dilution curve),
the appearance time (first second with arrivals) and the peak time of the
first pass (maximum within the first FIRST_PASS seconds).

Usage: bolus_arrival.py --run NAME DIR [--run NAME DIR ...] -o PREFIX
DIR holds *_events.csv files (one per seed) of one variant.
bolus_arrival.py --ids prints the vessel IDs for --flowLogEvents.
"""
import argparse
import collections
import csv
import glob
import json
import os
import statistics

HERE = os.path.dirname(os.path.abspath(__file__))
META = os.path.join(HERE, "..", "..", "bp3d_import", "model",
                    "vessels_closed_meta.csv")
SITES = [  # (label, BP3D file)
    ("R internal carotid a.", "FJ1682"), ("R renal a.", "FJ2038"),
    ("L femoral a.", "FJ2074"), ("L dorsalis pedis a.", "FJ2073"),
    ("R internal jugular v.", "FJ3585"), ("R renal v.", "FJ3577"),
    ("portal v. (trunk)", "FJ1853"), ("L femoral v.", "FJ2102"),
]


def site_vessels():
    by_file = collections.defaultdict(set)
    for r in csv.DictReader(open(META)):
        by_file[r["bp3d_file"]].add(int(r["ID"]))
    return {label: by_file[f] for label, f in SITES}


FIRST_PASS = 40


def arrivals(events_csv, sites):
    """site -> list of arrival times (s): one per particle and passage
    (consecutive entries into vessels of the same site within 3 s count
    as one passage)."""
    owner = {v: s for s, vs in sites.items() for v in vs}
    last = {}
    out = {s: [] for s in sites}
    for r in csv.DictReader(open(events_csv)):
        site = owner.get(int(r["vessel"]))
        if site is None:
            continue
        p, t = int(r["particle"]), float(r["t"])
        key = (site, p)
        if key not in last or t - last[key] > 3:
            out[site].append(t)
        last[key] = t
    return out


def quantile(xs, q):
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", nargs=2, action="append", metavar=("NAME", "DIR"))
    ap.add_argument("--ids", action="store_true")
    ap.add_argument("--particles", type=int, default=1000)
    ap.add_argument("--colors", nargs="*", default=[])
    ap.add_argument("--tmax", type=int, default=90)
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    sites = site_vessels()
    if a.ids:
        print(",".join(str(v) for vs in sites.values() for v in sorted(vs)))
        return
    result = {}
    for name, d in a.run:
        files = sorted(glob.glob(os.path.join(d, "*_events.csv")))
        per = collections.defaultdict(list)
        for f in files:
            for st, ts in arrivals(f, sites).items():
                per[st] += ts
        n = a.particles * len(files)
        res = {}
        for st, _ in SITES:
            ts = sorted(per[st])
            first = [t for t in ts if t <= FIRST_PASS]
            hist = collections.Counter(int(t) for t in first)
            res[st] = {"particles": n,
                       "first_pass_share": len(first) / n,
                       "appearance_s": ts[0] if ts else float("nan"),
                       "peak_s": (max(hist, key=lambda k: (hist[k], -k))
                                  if hist else float("nan")),
                       "first_pass_median_s": quantile(first, 0.5),
                       "first_pass_p10_s": quantile(first, 0.1),
                       "first_pass_p90_s": quantile(first, 0.9),
                       "times": ts}
        result[name] = res
    keys = ["first_pass_share", "appearance_s", "peak_s",
            "first_pass_median_s", "first_pass_p10_s", "first_pass_p90_s"]
    json.dump({n: {s: {k: r[k] for k in ["particles"] + keys}
                   for s, r in res.items()} for n, res in result.items()},
              open(a.output + ".json", "w"), indent=1)
    with open(a.output + ".csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["variant", "site", "particles"] + keys)
        for n, res in result.items():
            for st, _ in SITES:
                r = res[st]
                w.writerow([n, st, r["particles"]] + [r[k] for k in keys])
                print(f"{n:22s} {st:24s} first pass "
                      f"{100 * r['first_pass_share']:5.1f} %  appear "
                      f"{r['appearance_s']:4.0f}  peak {r['peak_s']:4.0f}  "
                      f"median {r['first_pass_median_s']:4.0f}  P10-P90 "
                      f"{r['first_pass_p10_s']:.0f}-{r['first_pass_p90_s']:.0f}")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(2, 4, figsize=(15, 6.4), sharex=True)
    for ax, (s, _) in zip(axs.flat, SITES):
        for i, (n, _) in enumerate(a.run):
            r = result[n][s]
            ts = r["times"]
            hist = collections.Counter(int(t) for t in ts)
            xs = list(range(0, a.tmax + 1))
            ys = [100 * hist.get(x, 0) / r["particles"] for x in xs]
            c = a.colors[i] if i < len(a.colors) else None
            ax.step(xs, ys, where="post", lw=1.6, color=c,
                    label=f"{n}: peak {r['peak_s']:.0f} s")
        ax.set_title(s, fontsize=10)
        ax.legend(fontsize=7, frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
    for ax in axs[1]:
        ax.set_xlabel("time after injection [s]")
    for ax in axs[:, 0]:
        ax.set_ylabel("arrivals [% of injected particles per s]")
    fig.suptitle("Bolus arrival curves (all particles injected in the "
                 "aorta ascendens at t = 0; peak = maximum of the first "
                 f"pass, t <= {FIRST_PASS} s)", fontsize=10)
    fig.tight_layout()
    for ext in ["png", "pdf", "svg"]:
        fig.savefig(f"{a.output}.{ext}", dpi=150)


if __name__ == "__main__":
    main()
