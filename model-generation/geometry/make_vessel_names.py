#!/usr/bin/env python3
"""Names of the BodyParts3D meshes used in the closed model, for display
(e.g. the injection site selection of the MEHLISSA GUI).

Input: the converter reports of bp3d_to_bvs.py (columns bp3d_file, klasse,
name), i.e. vessels_report.csv of the main run and brain_veins_report.csv of
the Anatomography 4.3i brain veins. The name column holds the concept names
of the OBJ header, separated by '|'; the OBJ headers cut long names, so the
last name of a file can be truncated.

Output: models/bp3d/bp3d_file_names.csv (bp3d_file, klasse, names),
keyed by the BP3D file ID, so it stays valid when the model is rebuilt and
the segment IDs change. Names: BodyParts3D, (c) The Database Center for Life
Science, CC BY 4.0.

Usage: make_vessel_names.py REPORT.csv [REPORT.csv ...] [--out PATH]
"""
import argparse
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("reports", nargs="+")
    ap.add_argument("--out", default=os.path.join(HERE, "..", "..", "models", "bp3d",
                                                  "bp3d_file_names.csv"))
    args = ap.parse_args(argv)
    meta = os.path.join(HERE, "..", "..", "models", "bp3d", "vessels_closed_meta.csv")
    used = {r["bp3d_file"] for r in csv.DictReader(open(meta))
            if r["bp3d_file"]}
    names = {}
    for path in args.reports:
        for r in csv.DictReader(open(path)):
            if r["bp3d_file"] in used:
                alts = [n.strip() for n in r["name"].split("|") if n.strip()]
                names[r["bp3d_file"]] = (r["klasse"], " | ".join(alts))
    missing = sorted(used - set(names))
    if missing:
        raise SystemExit(f"no names for {len(missing)} files: {missing[:10]}")
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["bp3d_file", "klasse", "names"])
        for k in sorted(names):
            w.writerow([k, *names[k]])
    print(f"{len(names)} files -> {args.out}")


if __name__ == "__main__":
    main()
