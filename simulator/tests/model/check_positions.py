#!/usr/bin/env python3
"""Invariant check for a MEHLISSA particle output (csvNano.csv format).

Every particle position must lie on its vessel: the distance to the straight
segment between start and stop point may not exceed the largest stream
offset (default 0.25 / 2 * sqrt(2) cm plus rounding of the output). With
--diameters (CSV id,diameter_cm, as passed to Mehlissa --diameterFile) the
stream grid scales with the diameter, and a position may not lie outside the
vessel radius of its own vessel instead.

Usage: check_positions.py <vessels.csv> <csvNano.csv> [--max-offset X]
                          [--diameters FILE]
"""
import argparse
import csv
import math
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("vessels")
    ap.add_argument("particles")
    ap.add_argument("--max-offset", type=float,
                    default=0.25 / 2 * math.sqrt(2) + 1e-3)
    ap.add_argument("--diameters", help="CSV id,diameter_cm")
    args = ap.parse_args()
    limit = {}
    if args.diameters:
        for row in csv.reader(open(args.diameters)):
            try:
                limit[int(row[0])] = float(row[1]) / 2 + 1e-3
            except (ValueError, IndexError):
                continue  # header or comment line
    seg = {}
    for row in csv.reader(open(args.vessels)):
        if row and row[0].strip():
            v = [float(x) for x in row[:8]]
            seg[int(v[0])] = (v[2:5], v[5:8])
    worst, bad, n = 0.0, 0, 0
    for row in csv.reader(open(args.particles)):
        p = [float(x) for x in row[1:4]]
        a, b = seg[int(row[5])]
        ab = [b[i] - a[i] for i in range(3)]
        ap_ = [p[i] - a[i] for i in range(3)]
        L2 = sum(x * x for x in ab)
        t = max(0.0, min(1.0, sum(ab[i] * ap_[i] for i in range(3)) / L2))
        d = math.dist(p, [a[i] + t * ab[i] for i in range(3)])
        n += 1
        worst = max(worst, d)
        if d > limit.get(int(row[5]), args.max_offset):
            bad += 1
            if bad <= 5:
                print(f"off vessel by {d:.3f} cm: {','.join(row)}")
    print(f"{n} positions, max distance to vessel {worst:.4f} cm, "
          f"{bad} beyond the allowed offset "
          f"({'vessel radius' if limit else f'{args.max_offset:.3f} cm'})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
