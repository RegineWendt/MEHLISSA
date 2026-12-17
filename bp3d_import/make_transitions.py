#!/usr/bin/env python3
"""Transition probabilities for branching vessels of a closed BVS model.

Writes the per-successor format read by MEHLISSA 2.0
(BloodCircuit::SetTransitionProbabilities):

    from_id,to_id,probability

At every vessel with more than one following vessel, the share of particles
entering following vessel k is

    p_k = d_k^n / sum_j d_j^n,

with d the vessel diameter and n = 3 (Murray's law: flow proportional to the
cube of the radius) or n = 2 (flow proportional to the cross-section, i.e.
equal mean velocity in all branches; sensitivity run).

Following vessels are found exactly like in MEHLISSA: the start point of the
following vessel equals the end point of the vessel (same text in the CSV).

Diameters come from the meta file (column diameter_cm). Kind-2 segments
(capillary transitions and heart) carry no diameter. ASSUMPTION: a Kind-2
segment gets the smaller of
  - the largest diameter of the vessels ending at its start point (feeding
    side) and
  - the largest diameter of the vessels starting at its end point (receiving
    side).
A capillary transition can carry at most what its feeding artery delivers and
what its receiving vein drains. Since only ratios enter p_k, a diameter error
common to all branches of a node (BP3D meshes are thinner than literature
values) cancels out; a non-uniform error does not.

Usage:
    python3 make_transitions.py model/vessels_closed.csv \
        model/vessels_closed_meta.csv -n 3 -o model/vessels_closed_transitions_d3.csv
"""
import argparse
import csv
import sys
from collections import defaultdict


def read_model(vessel_csv, meta_csv):
    """Returns ids, start/end keys and diameters (None if missing)."""
    starts, ends, kinds = {}, {}, {}
    with open(vessel_csv) as f:
        for row in csv.reader(f):
            if not row or not row[0].strip():
                continue
            vid = int(row[0])
            kinds[vid] = int(row[1])
            # exact coordinates as doubles, the same test MEHLISSA uses
            starts[vid] = tuple(float(v) for v in row[2:5])
            ends[vid] = tuple(float(v) for v in row[5:8])
    diameters = {}
    with open(meta_csv) as f:
        for row in csv.DictReader(f):
            d = row.get("diameter_cm", "").strip()
            diameters[int(row["ID"])] = float(d) if d else None
    missing = set(starts) - set(diameters)
    if missing:
        raise ValueError(f"{len(missing)} vessels missing in meta file, "
                         f"e.g. {sorted(missing)[:5]}")
    return starts, ends, kinds, diameters


def successors(starts, ends):
    """Following vessels of every vessel, ascending ID (as in MEHLISSA)."""
    by_start = defaultdict(list)
    for vid in sorted(starts):
        by_start[starts[vid]].append(vid)
    return {vid: by_start.get(ends[vid], []) for vid in starts}


def fill_kind2_diameters(starts, ends, diameters):
    """Diameter for segments without one, see ASSUMPTION in the module doc."""
    by_start, by_end = defaultdict(list), defaultdict(list)
    for vid in starts:
        by_start[starts[vid]].append(vid)
        by_end[ends[vid]].append(vid)
    filled = dict(diameters)
    for vid, d in diameters.items():
        if d is not None:
            continue
        feeding = [diameters[v] for v in by_end[starts[vid]]
                   if diameters[v] is not None]
        receiving = [diameters[v] for v in by_start[ends[vid]]
                     if diameters[v] is not None]
        sides = [max(x) for x in (feeding, receiving) if x]
        filled[vid] = min(sides) if sides else None
    return filled


def transitions(succ, diameters, exponent):
    """List of (from_id, to_id, p) for all branching vessels."""
    out = []
    for vid in sorted(succ):
        nxt = succ[vid]
        if len(nxt) < 2:
            continue
        ds = [diameters[v] for v in nxt]
        if any(d is None or d <= 0 for d in ds):
            raise ValueError(f"vessel {vid}: following vessel without "
                             f"diameter {list(zip(nxt, ds))}")
        weights = [d ** exponent for d in ds]
        total = sum(weights)
        out.extend((vid, v, w / total) for v, w in zip(nxt, weights))
    return out


def write(rows, path):
    with open(path, "w", newline="") as f:
        f.write("from_id,to_id,probability\n")
        for vid, to, p in rows:
            f.write(f"{vid},{to},{p:.12g}\n")  # sums to 1 within 1e-11


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vessels")
    ap.add_argument("meta")
    ap.add_argument("-n", "--exponent", type=float, default=3.0,
                    help="3 = Murray's law (default), 2 = cross-section")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args(argv)

    starts, ends, _, diameters = read_model(args.vessels, args.meta)
    succ = successors(starts, ends)
    dead = [v for v, n in succ.items() if not n]
    if dead:
        sys.exit(f"{len(dead)} vessels without following vessel: {dead[:10]}")
    filled = fill_kind2_diameters(starts, ends, diameters)
    rows = transitions(succ, filled, args.exponent)
    write(rows, args.output)
    n_branch = sum(1 for n in succ.values() if len(n) > 1)
    n_filled = sum(1 for v in diameters if diameters[v] is None)
    print(f"{len(starts)} vessels, {n_branch} branching, {len(rows)} lines, "
          f"exponent {args.exponent:g}, {n_filled} Kind-2 diameters filled "
          f"-> {args.output}")


if __name__ == "__main__":
    main()
