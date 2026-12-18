# MEHLISSA GUI

A small local web interface for MEHLISSA 2.0: set up a run, start it for
one or more seeds, follow the log, evaluate and compare runs, and show a run
in the visualizer (copy of BVS-Vis in `../visualizer`). The look follows the
"MEHLISSA next gen" workbench mockup; only options the simulator has today
are shown.

## Start

```
cd simulator/src && cmake . && make      # once, or use "Build Mehlissa" in the GUI
python3 simulator/gui/server.py            # opens http://127.0.0.1:8765/
```

Options: `--port`, `--bin PATH` (other executable), `--jobs N` (seeds run
in parallel, default: CPU cores - 1), `--no-browser`. Python 3.8+ standard
library only; the server listens on 127.0.0.1 only.

## What it does

* **Simulation Setup**: choose a config from `configs/`. Every field shows
  whether its value comes from the config or the simulator default; changed
  fields are highlighted and passed on the command line (the config file is
  not modified). The options are read from
  `src/experiments/start-mehlissa.cc` at start-up, so new simulator options
  appear automatically (under "Model parameters"). The command line of the
  first seed is shown for copying into scripts.
* **Injection site**: eleven strategic sites (aorta ascendens, arm veins
  left/right, right internal jugular and subclavian vein, femoral veins,
  left common carotid artery, hepatic artery, portal vein, inferior vena
  cava) are listed by name for both models (`gui/injection_sites.json`), or
  any vessel can be searched by name or ID. In the BP3D model a site is
  resolved by the mesh names (`models/bp3d/bp3d_file_names.csv`,
  written by `model-generation/geometry/make_vessel_names.py`) to the most upstream
  segment of the mesh, so it survives a rebuild of the model; names of the
  95-vessel model are in `models/old95/95_names.csv` (Table 1 of the model
  overview; vessel 95 has no name there).
* **Runs & Results**: every run gets its own folder `gui_runs/<id>/` with
  `manifest.json` (config, changed options, seeds, all command lines, git
  commit and whether the working tree had changes, times, exit codes), the
  logs, the flow logs and optionally the particle positions. The simulator
  runs in `simulator/run`, as the run scripts of the studies do, so results
  are identical to command-line runs with the same options (checked byte by
  byte for one BP3D run).
  * *Analyse* / *Compare*: circulation time, half circuits, portal share
    (two capillary beds), coverage over time, regional distribution, mean
    and standard deviation over seeds, computed with the functions of
    `evaluation/compare_models.py`; per-seed values go to
    `metrics_per_seed.csv`.
  * *Plausibility report*: `evaluation/flow_report.py` for one seed.
  * *Save as config*: writes the run's options as a new
    `configs/transport_<name>.cfg`.
* **Visualizer**: *Export & show* runs `evaluation/bvsvis_export.py` on the
  saved positions and opens the result in the visualizer
  (`visualizer/index.html?model=...&file=...`).

## Limits

* Only the transport scenario (`Mehlissa`), not `MehlissaCancer`.
* Positions files are large (about 46 bytes per particle and second).
* Region groups of the analysis exist for the 95-vessel and the BP3D model
  only.

Tests: `python3 -m unittest discover -s simulator/tests/gui`
