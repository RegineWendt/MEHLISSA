# BVS-Vis for MEHLISSA 2.0

Web-based visualizer for MEHLISSA particle output files (`--simFile`).
This folder starts as a copy of BVS-Vis (Wendt, Deter, Fischer 2020,
https://github.com/RegineWendt/BVS-Vis, commit 63e1370, `visualizer/` and
`scripts/transformcsv.py`) and is licensed under the GNU GPL v3 (see `LICENSE`),
independent of the MEHLISSA simulator sources.

## Start

Open `index.html` in a browser with WebGL (works from the file system), or
serve the folder, e.g. `python3 -m http.server 8080` in this folder and open
http://localhost:8080. With a web server, a file `csv/csvNano.csv` is loaded
on start, as in BVS-Vis.

`index.html?model=bp3d` (or `old95`, `bvs94`) selects the vessel model at
start. A particle file written by `evaluation/bvsvis_export.py` selects it by itself.

## Example runs

`examples/` holds one run per model with the final transport parameters
(ICRP 89 protocol, studies/molcom2027-bp3d-vs-old95/results/sensitivity/gap_fill_diameters): 1000 particles, 120 s, seed 1,
injection into the aorta ascendens, skip fix on, stream offsets scaled to the diameter (BP3D) and random stream after capillary beds (defaults since S16).

| file | config | model |
|---|---|---|
| `bp3d_1000p_120s.csv` | `transport_bp3d_icrp_vk.cfg` | BP3D, 5630 vessels, velocity law with threshold diameter |
| `old95_1000p_120s.csv` | `transport_old95_icrp.cfg` | old model, 95 vessels, ICRP parameters, head transition corrected |

Reproduce (from a directory one level below `simulator/`, e.g. `simulator/run`):

    Mehlissa --config ../configs/transport_bp3d_icrp_vk.cfg --seed 1 \
        --numOfParticles 1000 --simulationDuration 120 --simFile sim.csv
    python3 ../evaluation/bvsvis_export.py sim.csv ../visualizer/examples/bp3d_1000p_120s.csv --model bp3d

Choose them under "Example run" or load any file with "Change File"; with
a web server the BP3D example is loaded on start. The visualizer is a static
page, so it runs on any web server, e.g. GitHub Pages or
`python3 -m http.server` in this folder, without the MEHLISSA GUI. Opened
directly as a file (file://), browsers block loading the examples; "Change
File" still works there.

## Navigation

Besides the mouse (rotate, zoom, move as in BVS-Vis), the panel on the right
zooms (+/−), moves the view (arrows) and resets it (↺). Region buttons
(head, thorax, heart, abdomen, pelvis, arms, legs) frame a part of the body.
The regions are boxes from rough proportions of the body height of the
selected model, not segmented anatomy; "Heart" is a 20 cm box around the
origin, where both models have the heart. Keys: + and − zoom, W A S D move,
0 resets; the arrow keys still step through time.

## Vessel models

Presets in `models/*.js` are generated from the model CSVs:

    python3 simulator/evaluation/bvsvis_models.py

Re-run it whenever `models/bp3d/vessels_closed*.csv` changes, because
particle colours are looked up by vessel ID. Other vessel CSVs (BVS format,
8 or 9 columns) can be loaded in the browser with "Load CSV"; they are
coloured by kind only (artery, vein, organ).

## Particle files

| file | columns | mode |
|---|---|---|
| MEHLISSA `--simFile` | id,x,y,z,t,vessel,stream,... (12) | raw |
| BVS `csvNano.csv` | id,x,y,z,t,vessel,stream (7) | raw |
| `transformcsv.py` output | count,x,y,z,step (5) | heatmap |
| `evaluation/bvsvis_export.py` output | header line `# bvsvis v2 ...` | raw or heatmap |

Raw files are coloured by the vessel group of the current particle position
(or by the sign of z, as in BVS). MEHLISSA files can be loaded directly.
For long runs, reduce them first:

    python3 simulator/evaluation/bvsvis_export.py csvNano.csv vis.csv --model bp3d --every 5

Measured on the BP3D model, 8200 particles, 1800 s (779 MB raw output):
all steps 464 MB, every 5th step 93 MB (3.0 million rows). Both play in the
browser; above 4 million rows older steps are dropped while playing, so
jumping back is limited. `--heatmap` saves little in the 3D model (13.6
million points at 1 mm for 14.8 million particle rows), because particles
rarely share a rounded position. `transformcsv.py` is kept for BVS files;
it does not write the last time step.

## Changes against BVS-Vis

- exchangeable vessel models, coloured by vessel group with legend
- file type from header or column count instead of the ID sum
- MEHLISSA files (IDs from 0, duplicated rows at t = 0)
- particle colours by vessel group, simulation time in seconds
- warning if particle file and vessel model do not match
- camera fits the selected vessel model
- navigation panel with zoom, move and body region buttons
