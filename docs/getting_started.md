# Getting started

## 1. Build the simulator

Requirements: C++ compiler, CMake, Boost (`program_options`). On macOS e.g.
`brew install cmake boost`, on Ubuntu `apt install cmake libboost-program-options-dev`.
Windows: see [simulator/README_Windows_setup.md](../simulator/README_Windows_setup.md).

```
cd simulator/src
cmake .
make
```

This builds `simulator/bin/Mehlissa` (transport scenario) and
`simulator/bin/MehlissaCancer` (CAR-T scenario). The GUI can also build it
(button "Build Mehlissa").

## 2. Run a simulation

The paths inside the configs are relative to a working directory one level
below `simulator/`. Use `simulator/run/` (ignored by Git):

```
mkdir -p simulator/run && cd simulator/run
../bin/Mehlissa --config ../configs/transport_bp3d_icrp_vk.cfg \
    --seed 1 --numOfParticles 1000 --simulationDuration 120 \
    --simFile sim.csv --gwFile /dev/null --flowLog flow
```

Without `--config`, Mehlissa uses the same values as
`transport_bp3d_icrp_vk.cfg` (BP3D model). Options not set in a config keep
these built-in defaults, so the configs of the old model set every
model-specific option explicitly.

| Config (`simulator/configs/`) | Model | Parameters |
|---|---|---|
| `transport_bp3d_icrp_vk.cfg` | BP3D | ICRP 89 flows and transit times, velocity threshold law (primary; "vk" = former name "velocity knee") |
| `transport_old95_icrp.cfg` | old 95-segment model | ICRP 89 flows and transit times |
| `transport_old95.cfg` | old 95-segment model | published BVS parameters |
| `transport_bp3d_hybrid_d3.cfg` | BP3D | region shares of the old model, d^3 within regions |
| `variants/transport_*.cfg` | | sensitivity variants (see the comment at the top of each file) |

Frequently used options (they override the config): `--seed`,
`--numOfParticles`, `--simulationDuration`, `--injectionVessel`,
`--simFile` (particle positions per second, large: about 46 bytes per
particle and second, `none` to switch off), `--flowLog PREFIX` (vessel
entries and half circuits, needed by most evaluation scripts),
`--legacySkip 1` / `--legacyStreams 1` (behaviour of older versions, only for
regression tests).

## 3. GUI

```
python3 simulator/gui/server.py          # opens http://127.0.0.1:8765/
```

Set up runs, run several seeds, compare runs, show a run in the visualizer.
Runs are stored in `simulator/gui_runs/` (ignored by Git). Details:
[simulator/gui/README.md](../simulator/gui/README.md).

## 4. Visualizer

`simulator/visualizer/index.html` (based on BVS-Vis). Open it in a browser,
choose an example run or load a file exported with
`simulator/evaluation/bvsvis_export.py`. Details:
[simulator/visualizer/README.md](../simulator/visualizer/README.md).

The workflow `.github/workflows/visualizer-pages.yml` publishes the
visualizer on GitHub Pages on every push to `main` (expected URL
https://reginewendt.github.io/MEHLISSA/). It becomes active after the first
merge to `main`, once Settings > Pages > Source is set to "GitHub Actions".

## 5. Evaluation (`simulator/evaluation/`)

| Script | Purpose |
|---|---|
| `compare_models.py RUNDIR` | circulation times, half circuits, portal share, coverage, region shares over seeds |
| `flow_report.py` | plausibility report of one run (observed vs. expected vessel entries) |
| `region_coverage.py RUNDIR` | coverage of vessel length per body region over time |
| `circuit_times.py` | circulation time by first capillary bed, with figure |
| `bolus_arrival.py` | bolus arrival curves at selected vessels (event logs) |
| `bvsvis_export.py` | particle positions -> visualizer file |
| `bvsvis_models.py` | vessel models for the visualizer (re-run after a model change) |

A RUNDIR holds the flow logs of several seeds and a `manifest.txt`, as
written by `studies/*/analysis/run_comparison.sh` or by the GUI.

## 6. Tests

```
cd simulator
tests/regression/run_regression.sh bin v2      # old model against stored reference outputs
tests/regression/check_seeds.sh bin            # same seed -> same output
tests/model/run_bp3d_check.sh bin              # BP3D particles stay inside their vessels
python3 -m unittest discover -s tests/gui
python3 -m pytest tests/visualizer
cd ../model-generation && python3 -m pytest tests
```

## 7. Where results go

- Small, final result files (CSV, JSON, figures, typically < 5 MB per file)
  belong to a study: `studies/<study>/results/`, with a `README.md` that
  says which file belongs to which number or figure, and a `manifest.txt`
  per run (commit, seeds, particles, duration, configs).
- Raw output (positions, flow logs, event logs) stays outside Git. Keep it
  in a local data folder outside the repository and archive it with each
  release (e.g. Zenodo). Every run can be repeated from config, seed and
  commit.
- The BodyParts3D OBJ files are downloaded separately (see
  [model_generation.md](model_generation.md)) and are never committed.
