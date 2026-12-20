#!/usr/bin/env python3
"""Organ-level flow groups and target shares from ICRP Publication 89.

Writes two files for make_transitions.py (hybrid mode):
  <prefix>_groups.csv   id,group  for every first systemic capillary bed
  <prefix>_targets.csv  group,share_percent

Targets: ICRP Publication 89 (2002), Table 2.40, regional blood flow of the
adult male in % of cardiac output. Organs with their own capillary
transitions keep the ICRP value; left/right pairs are split 50/50.

  brain 12, kidneys 19 + adrenals 0.3, liver arterial 6.5, small + large
  intestine 14, spleen 3, pancreas 1, stomach and oesophagus 1, coronary 4,
  thyroid 1.5, gonads 0.05 + urinary bladder 0.06.

ASSUMPTION: the remaining "somatic" tissues (skeletal muscle 17, adipose 5,
skeleton 5, skin 5, lymph nodes 1.7, all other 1.39 = 35.09 %) are spread
over the body segments in proportion to their somatic mass: segment mass
(Plagenhoef et al. 1983, Res Q Exerc Sport 54:169, men, % of body mass)
times the ICRP reference body mass of 73 kg, minus the ICRP 89 (Table 2.8)
masses of the organs inside the segment. Bronchial flow (2.5 %) goes to
the thorax wall (no bronchial arteries in BP3D; decision 17.12.2026).

Groups of the transitions: body region from the meta label, refined by the
name of the feeding artery (BP3D isa_element_parts.txt): cerebral,
cerebellar, choroidal, pontine and basilar branches -> brain; thyroid
arteries -> thyroid; oesophageal arteries -> stomach/oesophagus; testicular
arteries -> gonads/bladder; colic (incl. ileocolic), sigmoid, rectal,
caecal and appendicular arteries -> large intestine, other intestinal
transitions -> small intestine (several large-intestine transitions lie in
the "spleen" or "pelvis" region by position). Brain, thyroid, head rest,
thorax wall, abdominal wall and pelvis are split into left and right halves
(x of the transition start), each with half the target. Liver
transitions fed by the portal vein are no first systemic beds.
"""
import argparse
import csv
import os
import sys
from collections import Counter

import make_kind2_times as k2

BODY_MASS_G = 73000                         # ICRP 89 adult male
# Plagenhoef 1983, men, % of body mass
SEGMENT_PERCENT = {"head": 8.26, "thorax": 20.1, "abdomen": 13.1,
                   "pelvis": 13.7, "upper arm": 3.25, "forearm": 1.87,
                   "hand": 0.65, "thigh": 10.5, "leg": 4.75, "foot": 1.43}
# ICRP 89 Table 2.8 adult male (g), organs inside the segments (with blood
# for heart and lungs, with contents for the GI tract)
ORGAN_MASS_G = {
    "head": {"brain": 1450, "thyroid": 20, "eyes": 15},
    "thorax": {"heart with blood": 840, "lungs with blood": 1200,
               "oesophagus": 40, "thymus": 25},
    "abdomen": {"liver": 1800, "kidneys": 310, "spleen": 150,
                "pancreas": 140, "stomach with contents": 400,
                "small intestine with contents": 1000,
                "right and left colon with contents": 525,
                "adrenals": 14, "gallbladder with contents": 68},
    "pelvis": {"rectosigmoid with contents": 145, "urinary bladder": 50,
               "prostate": 17, "testes and epididymes": 39},
}
ORGAN_TARGETS = {"brain": 12.0, "kidney L": 9.65, "kidney R": 9.65,
                 "liver arterial": 6.5, "small intestine": 10.0,
                 "large intestine": 4.0, "spleen": 3.0,
                 "pancreas": 1.0, "stomach/oesophagus": 1.0,
                 "coronary": 4.0, "thyroid": 1.5, "gonads/bladder": 0.11}
# groups split into a left and a right half (x >= 0 left, x < 0 right,
# start point of the transition), half the target each
SIDED = {"brain", "thyroid", "head rest", "thorax wall", "abdominal wall",
         "pelvis"}
SOMATIC_PERCENT = 17 + 5 + 5 + 5 + 1.7 + 1.39
BRONCHIAL_PERCENT = 2.5
# somatic groups: segment, bilateral
SOMATIC_GROUPS = {"head rest": ("head", False),
                  "thorax wall": ("thorax", False),
                  "abdominal wall": ("abdomen", False),
                  "pelvis": ("pelvis", False),
                  "upper arm": ("upper arm", True),
                  "forearm": ("forearm", True), "hand": ("hand", True),
                  "thigh/knee": ("thigh", True), "lower leg": ("leg", True),
                  "foot": ("foot", True)}


def somatic_mass():
    out = {}
    for seg, pct in SEGMENT_PERCENT.items():
        out[seg] = pct / 100 * BODY_MASS_G - sum(
            ORGAN_MASS_G.get(seg, {}).values())
    return out


def targets():
    """ICRP 89 flow share per region group (organs and somatic tissue by mass)."""
    mass = somatic_mass()
    # bilateral segments count twice in the total
    total = sum(mass[seg] * (2 if bi else 1)
                for seg, bi in SOMATIC_GROUPS.values())
    t = dict(ORGAN_TARGETS)
    for g, (seg, bi) in SOMATIC_GROUPS.items():
        share = SOMATIC_PERCENT * mass[seg] / total
        if bi:
            t[f"{g} L"] = share
            t[f"{g} R"] = share
        else:
            t[g] = share
    t["thorax wall"] += BRONCHIAL_PERCENT
    for g in SIDED:
        t[f"{g} L"] = t[f"{g} R"] = t.pop(g) / 2
    return t, mass


BRAIN = ("cerebral", "cerebellar", "choroidal", "pontine", "basilar")


def group_of(region, feed_name, feed_kind):
    """Region group of a capillary transition from its region and the name of
    the vessel that feeds it (None: not a separate group)."""
    n = feed_name.lower()
    if region == "lung":
        return None
    if region == "liver":
        return "liver arterial" if feed_kind == 0 else None
    if any(k in n for k in ("colic", "sigmoid", "rectal", "cecal",
                            "appendicular", "marginal artery of colon")):
        return "large intestine"
    if "oesophag" in n or "esophag" in n:
        return "stomach/oesophagus"
    if "testicular" in n:
        return "gonads/bladder"
    if region == "head/neck":
        if any(k in n for k in BRAIN):
            return "brain"
        if "thyroid" in n:
            return "thyroid"
        return "head rest"
    simple = {"kidney L": "kidney L", "kidney R": "kidney R",
              "intestine": "small intestine", "spleen": "spleen",
              "pancreas": "pancreas", "stomach": "stomach/oesophagus",
              "heart wall": "coronary", "pelvis": "pelvis",
              "thorax wall": "thorax wall",
              "abdominal wall": "abdominal wall"}
    if region in simple:
        return simple[region]
    for g in SOMATIC_GROUPS:
        for side in ("L", "R"):
            if region == f"{g} {side}":
                return region
    raise ValueError(f"no group for region {region!r}")


def read_names(path):
    names = {}
    for line in open(path):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 3:
            names.setdefault(p[2], p[1])
    return names


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vessels")
    ap.add_argument("meta")
    ap.add_argument("--names", default=os.path.join(
        here, "..", "..", "legacy", "bp3d_first_converter", "isa_element_parts.txt"))
    ap.add_argument("-o", "--prefix", required=True)
    a = ap.parse_args(argv)
    kinds, starts, ends, meta = k2.read(a.vessels, a.meta)
    names = read_names(a.names)
    geo = k2.kind2_geometry(kinds, starts, ends, meta)
    by_end = {}
    for v in starts:
        by_end.setdefault(ends[v], []).append(v)
    groups = {}
    for v, g in geo.items():
        region = g["label"].split(":")[-1].strip()
        feed = [w for w in by_end.get(starts[v], []) if kinds[w] != 2]
        # name of the nearest named feeding vessel
        name, seen, todo = "", set(), list(feed)
        while todo and not name:
            w = todo.pop(0)
            if w in seen:
                continue
            seen.add(w)
            name = names.get(meta[w]["bp3d_file"], "")
            if not name:
                todo += [x for x in by_end.get(starts[w], []) if kinds[x] != 2]
        grp = group_of(region, name, g["k_in"])
        if grp in SIDED:
            grp += " L" if starts[v][0] >= 0 else " R"
        if grp:
            groups[v] = grp
    t, mass = targets()
    missing = set(t) - set(groups.values())
    if missing:
        sys.exit(f"targets without capillary transition: {sorted(missing)}")
    with open(a.prefix + "_groups.csv", "w", newline="") as f:
        f.write("# make_flow_groups.py: first systemic capillary bed -> "
                "ICRP 89 flow group\nid,group\n")
        for v in sorted(groups):
            f.write(f"{v},{groups[v]}\n")
    with open(a.prefix + "_targets.csv", "w", newline="") as f:
        f.write("# ICRP 89 Table 2.40 (adult male, % of cardiac output); "
                "somatic tissues by segment mass, see make_flow_groups.py\n")
        f.write("# somatic mass (g): " + ", ".join(
            f"{s} {m:.0f}" for s, m in mass.items()) + "\n")
        f.write("group,share_percent\n")
        for g in sorted(t):
            f.write(f"{g},{t[g]:.4f}\n")
    c = Counter(groups.values())
    for g in sorted(t):
        print(f"{g:20s} {t[g]:6.2f} %  {c[g]:4d} transitions")
    print(f"sum {sum(t.values()):.2f} %")


if __name__ == "__main__":
    main()
