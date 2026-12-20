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

HYBRID MODE (--region-targets FILE): the share of the systemic flow that
reaches the first capillary bed of each body region (head/neck, kidneys,
abdominal organs, arms, pelvis/legs, trunk wall/heart) is set to given target
values, e.g. those of the old 95-vessel model; within a region the d^n rule
decides. Method: with the d^n probabilities, D_v[r] is the probability that
a particle in systemic artery v reaches its first capillary bed in region r
(absorbing chain), f_v the stationary flow and F_r the total flow into
region r. The target flow through v is
    f*_v = f_v * sum_r D_v[r] * T_r / F_r,
which conserves flow at every node because each region-specific flow
f_v D_v[r] is conserved. At every branching systemic artery the
probabilities become p*_k = f*_k / sum_j f*_j. All other nodes keep d^n.

Usage:
    python3 make_transitions.py model/vessels_closed.csv \
        model/vessels_closed_meta.csv -n 3 -o model/vessels_closed_transitions_d3.csv
    python3 make_transitions.py model/vessels_closed.csv \
        model/vessels_closed_meta.csv -n 3 \
        --region-targets model/region_targets_old95.csv \
        -o model/vessels_closed_transitions_hybrid_d3.csv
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


def read_kinds(vessel_csv):
    return {int(r[0]): int(r[1]) for r in csv.reader(open(vessel_csv))
            if r and r[0].strip()}


def label_group(meta, v):
    """Region group of a capillary transition from its meta label."""
    m = meta[v]
    if m.get("origin") != "capillary":
        return None
    return REGION_GROUPS.get(m.get("label", "").split(":")[-1].strip())


def read_groups(path):
    """CSV id,group: flow group of every first systemic capillary bed
    (e.g. from make_flow_groups.py); other vessels are not listed."""
    return {int(r["id"]): r["group"] for r in csv.DictReader(
        line for line in open(path) if not line.startswith("#"))}


def region_shares(succ, prob, kinds, meta, pi, groups=None):
    """Share of systemic first-bed flow per region group."""
    out = defaultdict(float)
    for v in succ:
        if kinds[v] != 0 or meta[v].get("circuit") != "systemic":
            continue
        for w, p in zip(succ[v], prob[v]):
            g = groups.get(w) if groups is not None else label_group(meta, w)
            if g:
                out[g] += pi[v] * p
    total = sum(out.values())
    return {g: x / total for g, x in out.items()}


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


# BP3D capillary regions (last part of the meta label) -> region groups of
# the old model. Lung and portal->liver beds are not first systemic beds.
REGION_GROUPS = {
    "head/neck": "head/neck",
    "kidney L": "kidneys", "kidney R": "kidneys",
    "liver": "abdominal organs", "stomach": "abdominal organs",
    "spleen": "abdominal organs", "intestine": "abdominal organs",
    "pancreas": "abdominal organs",
    "upper arm L": "arms", "upper arm R": "arms", "forearm L": "arms",
    "forearm R": "arms", "hand L": "arms", "hand R": "arms",
    "pelvis": "pelvis/legs", "thigh/knee L": "pelvis/legs",
    "thigh/knee R": "pelvis/legs", "lower leg L": "pelvis/legs",
    "lower leg R": "pelvis/legs", "foot L": "pelvis/legs",
    "foot R": "pelvis/legs",
    "thorax wall": "trunk wall/heart", "abdominal wall": "trunk wall/heart",
    "heart wall": "trunk wall/heart",
}


def read_targets(path):
    """Target flow share per region group, normalised to a sum of 1."""
    targets = {}
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("group,"):
            continue
        group, share = line.rsplit(",", 1)
        targets[group] = float(share)
    total = sum(targets.values())
    return {g: v / total for g, v in targets.items()}


def stationary(succ, prob, iterations=20000):
    """Stationary distribution of the jump chain (power iteration)."""
    ids = sorted(succ)
    pi = dict.fromkeys(ids, 1.0 / len(ids))
    for _ in range(iterations):
        new = dict.fromkeys(ids, 0.0)
        for v in ids:
            for w, p in zip(succ[v], prob[v]):
                new[w] += pi[v] * p
        delta = sum(abs(new[v] - pi[v]) for v in ids)
        pi = {v: 0.5 * (pi[v] + new[v]) for v in ids}
        if delta < 1e-13:
            break
    return pi


def hybrid(succ, prob, kinds, meta, targets, iterations=5000,
           bed_groups=None):
    """Rescale branch probabilities in the systemic arteries, see doc.
    bed_groups: optional dict capillary id -> group (default: meta label)."""
    groups = sorted(targets)
    arterial = {v for v in succ if kinds[v] == 0
                and meta[v].get("circuit") == "systemic"}

    def bed_group(v):
        if bed_groups is not None:
            return bed_groups.get(v)
        return label_group(meta, v)

    # D[v][g]: probability to reach the first capillary bed in group g
    D = {v: dict.fromkeys(groups, 0.0) for v in arterial}
    for _ in range(iterations):
        change = 0.0
        for v in arterial:
            new = dict.fromkeys(groups, 0.0)
            for w, p in zip(succ[v], prob[v]):
                if w in arterial:
                    for g in groups:
                        new[g] += p * D[w][g]
                else:
                    g = bed_group(w)
                    if g in new:
                        new[g] += p
            change += sum(abs(new[g] - D[v][g]) for g in groups)
            D[v] = new
        if change < 1e-12:
            break
    pi = stationary(succ, prob)
    # flow into each group's first beds
    F = dict.fromkeys(groups, 0.0)
    for v in arterial:
        for w, p in zip(succ[v], prob[v]):
            g = None if w in arterial else bed_group(w)
            if g in F:
                F[g] += pi[v] * p
    missing = [g for g in groups if F[g] <= 0]
    if missing:
        raise ValueError(f"no capillary bed reachable for {missing}")
    total = sum(F.values())
    scale = {g: targets[g] / (F[g] / total) for g in groups}

    def target_flow(v, w, p):
        # flow on edge v->w under d^n, split by destination region and
        # rescaled per region
        if w in arterial:
            return pi[v] * p * sum(D[w][g] * scale[g] for g in groups)
        g = bed_group(w)
        return pi[v] * p * (scale[g] if g in scale else 1.0)

    new_prob = dict(prob)
    for v in arterial:
        if len(succ[v]) < 2:
            continue
        flows = [target_flow(v, w, p) for w, p in zip(succ[v], prob[v])]
        tot = sum(flows)
        if tot > 0:
            new_prob[v] = [f / tot for f in flows]
    before = {g: F[g] / total for g in groups}
    return new_prob, before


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
    ap.add_argument("--region-targets",
                    help="CSV group,share_percent: hybrid mode (see doc)")
    ap.add_argument("--side-diameter", choices=["end-median", "min"],
                    default="end-median",
                    help="capillary transitions that leave the side of a "
                         "continuing artery: median diameter of the end "
                         "transitions of the region (default) or "
                         "min(feeding, receiving) (before 18.12.2026)")
    ap.add_argument("--groups",
                    help="CSV id,group of the first systemic capillary beds "
                         "(default: region groups from the meta label)")
    args = ap.parse_args(argv)

    starts, ends, _, diameters = read_model(args.vessels, args.meta)
    succ = successors(starts, ends)
    dead = [v for v, n in succ.items() if not n]
    if dead:
        sys.exit(f"{len(dead)} vessels without following vessel: {dead[:10]}")
    filled = fill_kind2_diameters(starts, ends, diameters)
    import make_kind2_times as k2
    k2.SIDE_RULE = args.side_diameter
    side = k2.side_diameters(read_kinds(args.vessels), starts, ends,
                             {int(r["ID"]): r for r in
                              csv.DictReader(open(args.meta))})
    filled.update(side)
    rows = transitions(succ, filled, args.exponent)
    if args.region_targets:
        kinds = read_kinds(args.vessels)
        meta = {int(r["ID"]): r for r in csv.DictReader(open(args.meta))}
        prob = {v: [1.0] + [0.0] * (len(n) - 1) for v, n in succ.items()}
        for vid, to, p in rows:
            prob[vid][succ[vid].index(to)] = p
        targets = read_targets(args.region_targets)
        bed_groups = read_groups(args.groups) if args.groups else None
        if bed_groups is not None:
            unknown = set(bed_groups.values()) - set(targets)
            if unknown:
                sys.exit(f"groups without target: {sorted(unknown)}")
        prob, before = hybrid(succ, prob, kinds, meta, targets,
                              bed_groups=bed_groups)
        rows = [(v, w, p) for v in sorted(succ) if len(succ[v]) > 1
                for w, p in zip(succ[v], prob[v])]
        after_pi = stationary(succ, prob)
        print("region shares of systemic first-bed flow, d^n -> hybrid "
              "(target):")
        check = region_shares(succ, prob, kinds, meta, after_pi, bed_groups)
        for g in sorted(targets):
            print(f"  {g:18s} {100 * before[g]:5.1f} % -> "
                  f"{100 * check.get(g, 0):5.1f} % ({100 * targets[g]:.1f} %)")
    write(rows, args.output)
    n_branch = sum(1 for n in succ.values() if len(n) > 1)
    n_filled = sum(1 for v in diameters if diameters[v] is None)
    print(f"{len(starts)} vessels, {n_branch} branching, {len(rows)} lines, "
          f"exponent {args.exponent:g}, {n_filled} Kind-2 diameters filled "
          f"({len(side)} side transitions: {args.side_diameter}) "
          f"-> {args.output}")


if __name__ == "__main__":
    main()
