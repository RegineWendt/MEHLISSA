#!/usr/bin/env python3
"""ICRP 89 flow targets for the 95-vessel model (fair comparison with the
BP3D model, model-generation/hemodynamics/make_flow_groups.py).

The published transition probabilities (models/old95/95_transitions.csv) are kept
as the rule within a group; the hybrid rescaling of make_transitions.py
sets the share of systemic flow entering each organ group to the ICRP 89
targets of the BP3D groups, summed to the coarser organs of the old model:

  Head (9)                 brain + thyroid + head rest
  Kidneys (40)             kidneys (+ adrenals)
  Liver (36)               liver arterial (no portal system in this model)
  Intestine (39)           small + large intestine + stomach/oesophagus +
                           pancreas
  Spleen (30)              spleen
  Chest and back (24)      thorax wall (incl. bronchial) + abdominal wall +
                           coronary (no heart wall organ)
  shoulder + upper arm     upper arm (per side)
  elbow / forearm          forearm (per side)
  hand                     hand
  pelvis and genitals      pelvis + gonads/bladder (per side, half each)
  hip                      thigh/knee
  knee                     lower leg
  foot                     foot
ASSUMPTION: shoulder and upper arm form one group; the published
probabilities split it.
Vessel 9 keeps its missing transition entry (published behaviour).
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")  # repository root
sys.path.insert(0, HERE)
import make_transitions as mt  # noqa: E402

ORGANS = {9: "head", 40: "kidneys", 36: "liver", 39: "intestine",
          30: "spleen", 24: "chest and back",
          11: "upper arm R", 15: "upper arm R", 17: "upper arm L",
          23: "upper arm L", 21: "forearm R", 29: "forearm L",
          27: "hand R", 33: "hand L", 51: "pelvis R", 47: "pelvis L",
          52: "thigh/knee R", 49: "thigh/knee L", 56: "lower leg R",
          54: "lower leg L", 60: "foot R", 59: "foot L"}
FROM_BP3D = {
    "head": ["brain L", "brain R", "thyroid L", "thyroid R", "head rest L",
             "head rest R"],
    "kidneys": ["kidney L", "kidney R"], "liver": ["liver arterial"],
    "intestine": ["small intestine", "large intestine",
                  "stomach/oesophagus", "pancreas"],
    "spleen": ["spleen"],
    "chest and back": ["thorax wall L", "thorax wall R", "abdominal wall L",
                       "abdominal wall R", "coronary"],
}
for side in "LR":
    for g in ["upper arm", "forearm", "hand", "thigh/knee", "lower leg",
              "foot"]:
        FROM_BP3D[f"{g} {side}"] = [f"{g} {side}"]
    FROM_BP3D[f"pelvis {side}"] = [f"pelvis {side}"]


def main():
    bp3d = mt.read_targets(os.path.join(
        ROOT, "models", "bp3d", "flow_icrp89_targets.csv"))
    targets = {g: sum(bp3d[x] for x in xs) for g, xs in FROM_BP3D.items()}
    gonads = bp3d["gonads/bladder"]
    targets["pelvis L"] += gonads / 2
    targets["pelvis R"] += gonads / 2
    assert abs(sum(targets.values()) - 1) < 1e-9, sum(targets.values())

    vessels = os.path.join(ROOT, "models", "old95", "95_vasculature.csv")
    starts, ends, kinds = {}, {}, {}
    for r in csv.reader(open(vessels)):
        if r and r[0].strip():
            v = int(r[0])
            kinds[v] = int(r[1])
            starts[v] = tuple(float(x) for x in r[2:5])
            ends[v] = tuple(float(x) for x in r[5:8])
    succ = mt.successors(starts, ends)
    prob = {v: [1.0] + [0.0] * (len(n) - 1) for v, n in succ.items()}
    for r in csv.reader(open(os.path.join(ROOT, "models", "old95", "95_transitions.csv"))):
        vals = [x.strip() for x in r if x.strip()]
        if vals:
            v = int(vals[0])
            prob[v] = [float(x) for x in vals[1:1 + len(succ[v])]]
    # all arteries are treated as systemic; the pulmonary artery has no
    # branch, so it is not changed
    meta = {v: {"circuit": "systemic", "origin": ""} for v in kinds}
    new_prob, before = mt.hybrid(succ, prob, kinds, meta, targets,
                                 bed_groups=ORGANS)
    pi = mt.stationary(succ, new_prob)
    after = mt.region_shares(succ, new_prob, kinds, meta, pi, ORGANS)
    out = os.path.join(ROOT, "models", "old95", "95_transitions_icrp89.csv")
    with open(out, "w") as f:
        f.write("from_id,to_id,probability\n")
        for v in sorted(succ):
            if len(succ[v]) > 1:
                for w, p in zip(succ[v], new_prob[v]):
                    f.write(f"{v},{w},{p:.12g}\n")
    for g in sorted(targets):
        print(f"{g:16s} {100 * before[g]:6.2f} -> {100 * after[g]:6.2f} "
              f"({100 * targets[g]:.2f}) %")
    print("->", out)


if __name__ == "__main__":
    main()
