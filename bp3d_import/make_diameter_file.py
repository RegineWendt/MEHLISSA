#!/usr/bin/env python3
"""Diameter of every vessel of the closed BP3D model for MEHLISSA
(--diameterFile, stream offsets scaled to the vessel).

Measured/imputed/literature diameters from the meta file; vessels without
one (capillary transitions, bridges, heart) get the diameter used for the
flow split in make_transitions.py (min(feeding, receiving); side capillary
transitions the median end-transition diameter of their region).

Usage: make_diameter_file.py vessels.csv meta.csv -o diameters.csv
"""
import argparse
import csv

import make_kind2_times as k2
import make_transitions as mt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("vessels")
    ap.add_argument("meta")
    ap.add_argument("-o", "--output", required=True)
    a = ap.parse_args(argv)
    starts, ends, kinds, diameters = mt.read_model(a.vessels, a.meta)
    filled = mt.fill_kind2_diameters(starts, ends, diameters)
    meta = {int(r["ID"]): r for r in csv.DictReader(open(a.meta))}
    filled.update(k2.side_diameters(kinds, starts, ends, meta))
    missing = [v for v, d in filled.items() if not d]
    if missing:
        raise SystemExit(f"{len(missing)} vessels without diameter: "
                         f"{missing[:10]}")
    with open(a.output, "w") as f:
        f.write("# make_diameter_file.py: meta diameters, Kind-2/bridges "
                "filled as in make_transitions.py\nid,diameter_cm\n")
        for v in sorted(filled):
            f.write(f"{v},{filled[v]:.4g}\n")
    print(f"{len(filled)} diameters -> {a.output}")


if __name__ == "__main__":
    main()
