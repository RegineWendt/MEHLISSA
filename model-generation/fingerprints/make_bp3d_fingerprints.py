#!/usr/bin/env python3
"""Fingerprint tissues of the TMBMC 2026 fingerprinting scenario for the
BodyParts3D model.

Each fingerprint tissue becomes the set of Kind-2 segments (capillary beds)
that belong to it; MEHLISSA treats them as one tissue
(fingerprint file line: organ_id,formation_time,further vessel IDs).
A bed is assigned by its region label and, where the region is too coarse,
by the BodyParts3D artery that feeds it (first upstream mesh segment).

Assumptions (BP3D has no own mesh for these supplies):
  pituitary gland -> all brain beds (cerebral/cerebellar supply), as the
                     old model used the whole head
  urinary bladder -> pelvic beds fed by the internal iliac artery
  esophagus       -> beds fed by the esophageal arteries
Heart: 'wall' = coronary beds (myocardium, default); 'chambers' = the heart
segments that all blood passes, as in the 95-vessel model.

Formation times: TMBMC 2026 Table V / models/old95/95_fingerprints.csv.

Also writes the readout vessels at the left wrist (capillary beds of the
left hand, the counterpart of vessel 33 'Left hand' of the old model) to
models/bp3d/bp3d_readout_wrist_left.txt (comma-separated IDs).

Usage: make_bp3d_fingerprints.py [--heart wall|chambers] [--out FILE]
"""
import argparse
import collections
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BP3D = os.path.join(HERE, "..", "..", "models", "bp3d")

# fingerprint tissue -> formation time in s
TIMES = {"head": 13.43, "esophagus": 16.47, "stomach": 17.18,
         "liver": 21.71, "intestine": 11.75, "kidney": 26.9,
         "urinary bladder": 17.74, "heart": 19.4, "lung": 15.99}
BRAIN = ("cerebral", "cerebellar", "pontine", "choroidal", "communicating",
         "internal carotid")


def load():
    meta = {int(r["ID"]): r for r in csv.DictReader(
        open(os.path.join(BP3D, "vessels_closed_meta.csv")))}
    names = {r["bp3d_file"]: r["names"].split(" | ")[0] for r in
             csv.DictReader(open(os.path.join(BP3D, "bp3d_file_names.csv")))}
    geo = {}
    for row in csv.reader(open(os.path.join(BP3D, "vessels_closed.csv"))):
        geo[int(row[0])] = (tuple(row[2:5]), tuple(row[5:8]))
    return meta, names, geo


def feeder(i, meta, geo, ends):
    """BodyParts3D mesh of the first upstream segment from mesh data."""
    queue, seen = list(ends.get(geo[i][0], [])), set()
    while queue:
        j = queue.pop(0)
        if j in seen:
            continue
        seen.add(j)
        if meta[j]["origin"] == "bp3d":
            return meta[j]["bp3d_file"]
        queue += ends.get(geo[j][0], [])
    return None


def tissues(heart="wall"):
    meta, names, geo = load()
    ends = collections.defaultdict(list)
    for i, (_, end) in geo.items():
        ends[end].append(i)
    out = collections.defaultdict(list)
    for i, r in meta.items():
        if r["Kind"] != "2" or r["origin"] == "heart":
            continue
        region = r["label"].split(": ")[-1]
        fname = names.get(feeder(i, meta, geo, ends), "")
        if region == "head/neck" and any(b in fname for b in BRAIN):
            out["head"].append(i)
        elif "esophageal" in fname:
            out["esophagus"].append(i)
        elif region == "pelvis" and fname == "internal iliac artery":
            out["urinary bladder"].append(i)
        elif region in ("stomach", "liver", "intestine", "lung"):
            out[region].append(i)
        elif region in ("kidney L", "kidney R"):
            out["kidney"].append(i)
        elif region == "heart wall" and heart == "wall":
            out["heart"].append(i)
    if heart == "chambers":
        out["heart"] = sorted(i for i, r in meta.items()
                              if r["origin"] == "heart")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--heart", choices=("wall", "chambers"), default="wall")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    out = a.out or os.path.join(
        BP3D, "bp3d_fingerprints.csv" if a.heart == "wall"
        else "bp3d_fingerprints_heartchambers.csv")
    t = tissues(a.heart)
    with open(out, "w") as f:
        for name, time in TIMES.items():
            ids = sorted(t[name])
            if not ids:
                raise SystemExit("no segments for " + name)
            f.write(", ".join([str(ids[0]), str(time)] +
                              [str(i) for i in ids[1:]]) + "\n")
            print(f"{name:16s} {len(ids):4d} segments, organ id {ids[0]}")
    print("written", out)
    meta, _, _ = load()
    wrist = sorted(i for i, r in meta.items() if r["Kind"] == "2" and
                   r["label"].split(": ")[-1] == "hand L")
    wfile = os.path.join(BP3D, "bp3d_readout_wrist_left.txt")
    with open(wfile, "w") as f:
        f.write(",".join(map(str, wrist)) + "\n")
    print(f"wrist readout    {len(wrist):4d} segments -> {wfile}")


if __name__ == "__main__":
    main()
