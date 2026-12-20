#!/usr/bin/env python3
"""Compare two MEHLISSA particle outputs by vessel occupancy.

Occupancy of a vessel = share of all particle-seconds spent in it (column 6
of csvNano.csv). Used when trajectories are not byte-identical (e.g. after a
change of floating-point arithmetic) to show that the distribution of
particles over the vessels is unchanged.

Usage: compare_occupancy.py <a.csv> <b.csv> [--tol PERCENT_POINTS]
"""
import argparse
import collections
import sys


def occupancy(path):
    """Share of particle entries per vessel (%) and total number of entries."""
    count = collections.Counter()
    for line in open(path):
        fields = line.split(",")
        if len(fields) > 5:
            count[int(fields[5])] += 1
    total = sum(count.values())
    return {k: 100.0 * v / total for k, v in count.items()}, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--tol", type=float, default=0.5,
                    help="max. allowed difference per vessel in percent points")
    args = ap.parse_args()
    oa, na = occupancy(args.a)
    ob, nb = occupancy(args.b)
    keys = sorted(set(oa) | set(ob))
    diffs = sorted(((abs(oa.get(k, 0) - ob.get(k, 0)), k) for k in keys),
                   reverse=True)
    print(f"particle-seconds: {na} / {nb}, vessels: {len(oa)} / {len(ob)}")
    print("largest differences (percent points, vessel):",
          ", ".join(f"{d:.3f} ({k})" for d, k in diffs[:5]))
    ok = diffs[0][0] <= args.tol
    print("OK" if ok else f"FAILED: difference above {args.tol} percent points")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
