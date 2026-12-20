#!/usr/bin/env python3
"""Converts vessel models into preset files for the visualizer.

The visualizer (simulator/visualizer) must also work when index.html is
opened directly from disk (file://), where browsers block fetch() of local
files. Models are therefore shipped as small JavaScript files that register
themselves in the global object BVSVIS_MODELS, as BVS-Vis did with
vasculature.js.

Each segment gets a colour group. Without a meta file the group follows the
vessel kind of the CSV (0 artery, 1 vein, 2 organ). With the meta file of the
BP3D model (columns origin, circuit, label) the groups follow the colour
scheme of the project figures (bridges, capillary transitions, portal and
pulmonary vessels, heart).

Usage (paths relative to the repository root):
  python3 simulator/evaluation/bvsvis_models.py            # all presets
  python3 simulator/evaluation/bvsvis_models.py --name X --vessels X.csv \
      [--meta X_meta.csv] [--label "..."]                # one model
"""
import argparse
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
OUT_DIR = os.path.join(HERE, "..", "visualizer", "models")

# Colour groups, shared with the visualizer (legend and particle colours).
GROUPS = [
    ("artery", "Artery", "#d62728"),
    ("vein", "Vein", "#1f4fd1"),
    ("artery_bridge", "Artery bridge / gap fill", "#ff9900"),
    ("vein_bridge", "Vein bridge / gap fill", "#6fc3ff"),
    ("capillary_companion", "Capillary transition (companion vein)",
     "#1a7f37"),
    ("capillary_nearest", "Capillary transition (nearest vein)", "#7ed957"),
    ("portal", "Portal vein system", "#8e44ad"),
    ("pulmonary_artery", "Pulmonary artery", "#ff69b4"),
    ("pulmonary_vein", "Pulmonary vein", "#20c5c5"),
    ("heart", "Heart", "#000000"),
    ("organ", "Organ / capillary bed (old model)", "#1a7f37"),
]
GROUP_INDEX = {g[0]: i for i, g in enumerate(GROUPS)}

# Built-in presets: name -> (label, vessel csv, meta csv or None)
PRESETS = {
    "bvs94": ("BloodVoyagerS (94 vessels)",
              "simulator/visualizer/models/bvs94_vasculature.csv", None),
    "old95": ("MEHLISSA old model (95 vessels)",
              "models/old95/95_vasculature.csv", None),
    "bp3d": ("BodyParts3D model (closed circulation)",
             "models/bp3d/vessels_closed.csv",
             "models/bp3d/vessels_closed_meta.csv"),
}


def read_vessels(path):
    """Returns a list of (id, kind, x1, y1, z1, x2, y2, z2).

    Accepts the 8-column BVS format and the 9-column MEHLISSA format
    (trailing comma or extra column), integers or decimals. Lines that do not
    start with a number (header, comments) are skipped.
    """
    rows = []
    with open(path, newline="") as f:
        for line in csv.reader(f):
            if not line or not line[0].strip().lstrip("-").isdigit():
                continue
            vid, kind = int(line[0]), int(line[1])
            coords = [float(v) for v in line[2:8]]
            rows.append((vid, kind, *coords))
    ids = [r[0] for r in rows]
    if ids != list(range(1, len(rows) + 1)):
        raise ValueError(f"{path}: vessel IDs must be 1..N in order")
    return rows


def group_from_kind(kind):
    return {0: "artery", 1: "vein", 2: "organ"}.get(kind, "organ")


def group_from_meta(meta):
    """Colour group of one BP3D segment from its meta row."""
    origin, circuit = meta["origin"], meta["circuit"]
    kind = int(meta["Kind"])
    if origin == "heart":
        return "heart"
    if origin == "capillary":
        return ("capillary_companion" if "(companion)" in meta["label"]
                else "capillary_nearest")
    if circuit == "portal":
        return "portal"
    if circuit == "pulmonary":
        return "pulmonary_artery" if kind == 0 else "pulmonary_vein"
    if origin in ("bridge", "gapfill"):
        return "artery_bridge" if kind == 0 else "vein_bridge"
    return "artery" if kind == 0 else "vein"


def build_model(name, label, vessels_path, meta_path=None):
    """Vessel coordinates and colour groups of one network as a visualizer model (dict)."""
    rows = read_vessels(vessels_path)
    groups = [group_from_kind(r[1]) for r in rows]
    if meta_path:
        with open(meta_path, newline="") as f:
            meta = {int(m["ID"]): m for m in csv.DictReader(f)}
        if set(meta) != {r[0] for r in rows}:
            raise ValueError(f"{meta_path}: IDs do not match {vessels_path}")
        for i, r in enumerate(rows):
            if int(meta[r[0]]["Kind"]) != r[1]:
                raise ValueError(f"vessel {r[0]}: kind differs in meta file")
            groups[i] = group_from_meta(meta[r[0]])
    coords = []
    for r in rows:
        coords.extend(round(v, 3) for v in r[2:8])
    return {
        "name": name,
        "label": label,
        "source": os.path.relpath(vessels_path, ROOT),
        "count": len(rows),
        # flat list x1,y1,z1,x2,y2,z2 per vessel, vessel i at index 6*(i-1)
        "coords": coords,
        "kinds": [r[1] for r in rows],
        "groups": [GROUP_INDEX[g] for g in groups],
    }


def write_js(model, out_dir):
    """Writes a model as <name>.js for the visualizer; returns the path."""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, model["name"] + ".js")
    with open(path, "w") as f:
        f.write("// Generated by simulator/evaluation/bvsvis_models.py from "
                + model["source"] + ". Do not edit.\n")
        f.write("var BVSVIS_MODELS = BVSVIS_MODELS || {};\n")
        f.write("BVSVIS_MODELS[" + json.dumps(model["name"]) + "] = ")
        f.write(json.dumps(model, separators=(",", ":")))
        f.write(";\n")
    return path


def write_groups_js(out_dir):
    """Writes groups.js with the labels and colours of the vessel groups."""
    path = os.path.join(out_dir, "groups.js")
    groups = [{"key": k, "label": lab, "color": col} for k, lab, col in GROUPS]
    with open(path, "w") as f:
        f.write("// Generated by simulator/evaluation/bvsvis_models.py. "
                "Do not edit.\n")
        f.write("var BVSVIS_GROUPS = " + json.dumps(groups, indent=1) + ";\n")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", help="model key (default: all presets)")
    ap.add_argument("--vessels", help="vessel CSV")
    ap.add_argument("--meta", help="optional meta CSV (BP3D)")
    ap.add_argument("--label", help="name shown in the visualizer")
    ap.add_argument("--out", default=OUT_DIR, help="output folder")
    args = ap.parse_args()

    jobs = []
    if args.name:
        if not args.vessels:
            ap.error("--vessels is required together with --name")
        jobs.append((args.name, args.label or args.name, args.vessels,
                     args.meta))
    else:
        for name, (label, vessels, meta) in PRESETS.items():
            jobs.append((name, label, os.path.join(ROOT, vessels),
                         os.path.join(ROOT, meta) if meta else None))
    print(write_groups_js(args.out))
    for name, label, vessels, meta in jobs:
        model = build_model(name, label, vessels, meta)
        path = write_js(model, args.out)
        print(f"{path}: {model['count']} vessels")


if __name__ == "__main__":
    main()
