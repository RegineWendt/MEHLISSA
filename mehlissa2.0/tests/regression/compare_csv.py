#!/usr/bin/env python3
"""Compare a MEHLISSA particle output CSV against a reference CSV.

Exact mode (default): files must be identical line by line.
Tolerance mode (--pos-tol X): columns given by --pos-cols are compared
numerically with absolute tolerance X, all other columns must match exactly.
Reference files may be gzip-compressed (*.gz).
"""
import argparse
import gzip
import sys


def open_text(path):
    return gzip.open(path, "rt") if path.endswith(".gz") else open(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reference")
    ap.add_argument("candidate")
    ap.add_argument("--pos-tol", type=float, default=None,
                    help="absolute tolerance for position columns")
    ap.add_argument("--pos-cols", default="1,2,3",
                    help="0-based indices of position columns (default x,y,z)")
    ap.add_argument("--max-report", type=int, default=10)
    args = ap.parse_args()
    pos_cols = {int(c) for c in args.pos_cols.split(",")}

    with open_text(args.reference) as fr, open_text(args.candidate) as fc:
        ref = fr.read().splitlines()
        cand = fc.read().splitlines()

    errors = 0
    max_dev = 0.0
    if len(ref) != len(cand):
        print(f"line count differs: reference {len(ref)}, candidate {len(cand)}")
        errors += 1
    for n, (a, b) in enumerate(zip(ref, cand), start=1):
        if a == b:
            continue
        if args.pos_tol is None:
            errors += 1
        else:
            fa, fb = a.split(","), b.split(",")
            bad = len(fa) != len(fb)
            for i, (x, y) in enumerate(zip(fa, fb)):
                if bad:
                    break
                if i in pos_cols:
                    dev = abs(float(x) - float(y))
                    max_dev = max(max_dev, dev)
                    bad = dev > args.pos_tol
                else:
                    bad = x != y
            if not bad:
                continue
            errors += 1
        if errors <= args.max_report:
            print(f"line {n}:\n  ref  {a}\n  cand {b}")
    if args.pos_tol is not None:
        print(f"max position deviation: {max_dev:.3g}")
    print("OK" if errors == 0 else f"FAILED: {errors} differing lines")
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
