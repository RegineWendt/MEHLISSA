#!/usr/bin/env python3
"""Prepares a MEHLISSA particle file (--simFile) for the visualizer.

MEHLISSA writes one row per particle and second:
  id,x,y,z,t,vessel,stream,is_nc,is_nl,target,detected,type
Long runs with many particles (e.g. 8200 particles over 1800 s, about
15 million rows) exceed what a browser keeps in memory (the visualizer holds
at most 4 million rows and drops older steps). This tool streams the file
once and writes a smaller file:

  raw mode      id,x,y,z,t,vessel       (one row per particle and kept step)
  heatmap mode  count,x,y,z,t           (particles per rounded position)

Both start with a header line that the visualizer reads:
  # bvsvis v2 mode=raw model=bp3d time=s ...

Reductions (all optional, deterministic):
  --every K        keep every K-th time step (by step index, step 0 kept)
  --particles N    keep particles with id < N (IDs are assigned in injection
                   order, so this is a fixed subset, the same for every seed)
  --digits D       round coordinates to D decimals (cm); raw default 2
  --heatmap        aggregate particles per rounded position and step

Particles listed twice within one step (MEHLISSA prints the injection state
and the first step both at t = 0) are written once, with the last position.

Usage:
  bvsvis_export.py csvNano.csv out.csv --model bp3d [--every 2] \
      [--particles 2000] [--heatmap --digits 1]
"""
import argparse
import os
import sys


def iter_steps(lines):
    """Yields (time_string, {id: row}) per time step of a particle file.

    Rows are lists of strings. A step ends when column 4 changes, as in the
    visualizer. Comment lines (#) and rows with fewer than 5 columns are
    skipped.
    """
    current_t = None
    rows = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cols = line.split(",")
        if len(cols) < 5:
            continue
        if cols[4] != current_t:
            if current_t is not None:
                yield current_t, rows
            current_t = cols[4]
            rows = {}
        rows[cols[0]] = cols  # later duplicate wins
    if current_t is not None:
        yield current_t, rows


def fmt(value, digits):
    """Rounds a coordinate string; avoids '-0' after rounding."""
    v = round(float(value), digits)
    if v == 0:
        v = 0.0
    return f"{v:.{digits}f}".rstrip("0").rstrip(".") if digits > 0 else str(int(v))


def export(lines, out, model, every=1, particles=None, digits=None,
           heatmap=False, source=""):
    """Writes the reduced file to the open text stream out.

    Returns a dict with counts (steps, rows read and written).
    """
    if every < 1:
        raise ValueError("--every must be >= 1")
    if digits is None:
        digits = 1 if heatmap else 2
    mode = "heatmap" if heatmap else "raw"
    header = (f"# bvsvis v2 mode={mode} model={model} time=s every={every} "
              f"digits={digits}")
    if particles is not None:
        header += f" particles={particles}"
    if source:
        header += f" source={os.path.basename(source)}"
    out.write(header + "\n")

    stats = {"steps_in": 0, "steps_out": 0, "rows_out": 0,
             "max_particles": 0}
    for index, (t, rows) in enumerate(iter_steps(lines)):
        stats["steps_in"] += 1
        if index % every != 0:
            continue
        stats["steps_out"] += 1
        selected = [r for pid, r in rows.items()
                    if particles is None or int(pid) < particles]
        stats["max_particles"] = max(stats["max_particles"], len(selected))
        if heatmap:
            counts = {}
            for r in selected:
                key = (fmt(r[1], digits), fmt(r[2], digits), fmt(r[3], digits))
                counts[key] = counts.get(key, 0) + 1
            for (x, y, z), n in counts.items():
                out.write(f"{n},{x},{y},{z},{t}\n")
            stats["rows_out"] += len(counts)
        else:
            for r in selected:
                vessel = r[5] if len(r) > 5 else "0"
                out.write(f"{r[0]},{fmt(r[1], digits)},{fmt(r[2], digits)},"
                          f"{fmt(r[3], digits)},{t},{vessel}\n")
            stats["rows_out"] += len(selected)
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Prepare a MEHLISSA particle file for the visualizer.")
    ap.add_argument("input", help="MEHLISSA --simFile output")
    ap.add_argument("output", help="file for the visualizer")
    ap.add_argument("--model", required=True,
                    help="vessel model key in the visualizer "
                         "(bvs94, old95, bp3d or own)")
    ap.add_argument("--every", type=int, default=1,
                    help="keep every K-th time step (default 1)")
    ap.add_argument("--particles", type=int, default=None,
                    help="keep particles with id < N")
    ap.add_argument("--digits", type=int, default=None,
                    help="decimals of the coordinates in cm "
                         "(default 2 raw, 1 heatmap)")
    ap.add_argument("--heatmap", action="store_true",
                    help="aggregate particles per rounded position")
    args = ap.parse_args(argv)

    with open(args.input) as f, open(args.output, "w") as out:
        stats = export(f, out, args.model, args.every, args.particles,
                       args.digits, args.heatmap, args.input)
    size = os.path.getsize(args.output) / 1e6
    print(f"{args.output}: {stats['steps_out']} of {stats['steps_in']} steps, "
          f"{stats['rows_out']} rows, up to {stats['max_particles']} "
          f"particles per step, {size:.1f} MB", file=sys.stderr)
    if stats["rows_out"] > 4_000_000:
        print("note: more than 4 million rows; the visualizer will drop "
              "older steps while playing (use --every, --particles or "
              "--heatmap)", file=sys.stderr)


if __name__ == "__main__":
    main()
