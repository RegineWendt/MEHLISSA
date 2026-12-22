Note: since 22.12.2026 the files here are from the rebuilt model (5636
segments, see `../../CHANGES_rebuild_acoa.md`); the text below describes how
the stream change of 18.12. was introduced (numbers of the earlier model).

# Main runs: streams scaled to the vessel diameter, random stream after a capillary bed

Introduced on 18.12.2026 (stream change only in Kind-2 segments kept,
point 1 implemented; stream mapping at bifurcations and margination are
outlook).

1. `--diameterFile` (CSV id,diameter_cm; BP3D: `models/bp3d/vessels_closed_diameters.csv`
   from `make_diameter_file.py`): the 21-stream grid spans 0.8 x diameter
   instead of the fixed 0.25 cm of BVS; the outermost stream lies at
   0.89 of the radius. Checked on a 1000-particle run: perpendicular
   distance / radius median 0.80, max 0.897 (before: up to 2.8 radii,
   particles outside thin vessels). The old model has no diameters and
   keeps the 0.25 cm grid.
2. Leaving a Kind-2 segment (capillary bed, organ, heart) a particle enters a
   uniformly random stream of the next vessel (complete mixing in the bed;
   streams are cells of equal cross-section). Default; `--legacyStreams 1`
   keeps the stream (BVS; used by the regression tests).

Effect (10 seeds x 1000 particles x 1800 s; before = `../sensitivity/side_transitions`): mean full
circulation +0.1-0.2 s in all models (old 35.9 -> 36.1, old ICRP 45.6 ->
45.8, BP3D ICRP 48.4 -> 48.5 s); medians, P5-P95, portal share and coverage
unchanged within 0.3 percentage points. The change is about where the
particles are, not how long they take.
