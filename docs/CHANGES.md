# Changes since main a98d1ec (August 2026)

Summary of what changed between `main` (a98d1ec) and the BP3D release state.
Details are in the linked documents and in the commit history.

## 1. Repository layout

| Before (main) | Now |
|---|---|
| `mehlissa2.0/` | `simulator/` (src, configs, evaluation, gui, visualizer, tests) |
| `mehlissa2.0/data/` | `models/old95/` |
| – | `models/bp3d/` (new body model) |
| – | `model-generation/` (geometry and hemodynamics scripts) |
| – | `studies/` (reproducible studies with results) |
| `mehlissa/` (ns-3 version), `bodymodels/`, `Images/`, `fingerprint.csv`, `README.adoc` | `legacy/` (see `legacy/README.md`) |
| `docs/IST_ANALYSE.md`, `docs/ROADMAP.md` | `docs/archive/` |

New at the root: `README.md`, `LICENSE`, `CITATION.cff`.

## 2. Simulator bug fixes

Each fix is the default now. Where results change, a flag restores the old behaviour.

| Fix | Old behaviour |
|---|---|
| Particles no longer skip the rest of a vessel after a transfer | `--legacySkip 1` |
| `--seed` works (a local variable hid the generator; seed 5489 = old output) | – |
| `Position::CalcDistance` uses z (`b.z - b.z` → `b.z - a.z`) | – |
| CSV reader: decimal coordinates, input checks, any number of successors | – |
| Movement in 3D instead of x/y only; organs without z special case | – |
| Old model: vessel 9 (head) now drains 50:50 into both jugular veins (vein 83 was never visited); original file kept as `95_transitions_published.csv` | use that file |
| Fingerprinting also checks vessels passed within a time step, not only the vessel at the step boundary | `--legacyFingerprintCheck 1` |

## 3. New options and defaults

- `Mehlissa` (`start-mehlissa.cc`) is built again. Defaults point to the BP3D model
  (same as `configs/transport_bp3d_icrp_vk.cfg`); the old model runs with
  `--config ../configs/transport_old95.cfg`. `MehlissaCancer` keeps the old model.
- New options: `--config`, `--seed`, `--transitTimeFile`, `--diameterFile`,
  `--kind2TransitTime`, `--heartVessels`, `--heartTransitTime`, `--injectionVessel`,
  `--flowLog`, `--fingerprintLog`, `--fingerprintReadout`, `--simFile none`.
- Stream spacing scales with the vessel diameter; particles pick a random stream
  after a capillary transition (`--legacyStreams 1` = old fixed streams).
- Transition files use `from_id,to_id,probability` (old format still readable).

## 4. Models

- `models/old95`: vessel 9 fix (above), vessel names, ICRP 89 transition and time files.
- `models/bp3d`: closed whole-body model from BodyParts3D 4.0 (5636 segments,
  4453 nodes, 924 capillary transitions, 104.4 m of vessels), diameters,
  ICRP 89 flows, transit times, vessel names. Sensitivity variants in `variants/`,
  intermediate files in `intermediate/`.
- Rebuild of 22.12.2026: the anterior communicating artery and a diagonal
  branch of the LAD were missing in the first model (5630 segments) and are
  now included; vessel IDs shifted (heart 4076-4084, aorta ascendens 2428).
  Effect on the study: `studies/molcom2027-bp3d-vs-old95/CHANGES_rebuild_acoa.md`.

## 5. Model generation

`model-generation/` rebuilds every model file; the commands are in
[model_generation.md](model_generation.md). Velocity law "knee" is now called
"threshold" (`icrp_times.py --velocity threshold`, time files `*_threshold.csv`).
Config and result names keep the short form `icrp_vk`.

## 6. Tools

- Local web GUI (`simulator/gui`), named injection sites.
- BVS-Vis visualizer with the BP3D model, navigation buttons and example runs,
  published on GitHub Pages (`.github/workflows/`).
- Evaluation scripts in `simulator/evaluation` (circulation times, coverage, bolus, export).
- Configs: four main configs in `simulator/configs`, sensitivity configs in `configs/variants/`.
- Tests: regression (old model byte-identical with legacy flags), seeds, BP3D
  defaults and positions, GUI, visualizer, model generation.

## 7. Studies

- `studies/molcom2027-bp3d-vs-old95/`: old vs BP3D model, published vs ICRP 89 parameters.
- `studies/fingerprinting-tmbmc2026/`: reproduction of the proteome fingerprinting
  paper and the same scenario on BP3D.

## 8. Licenses and literature

- Code GPLv2 (as in the file headers), visualizer GPLv3, `models/old95` and study
  results CC BY 4.0, `models/bp3d` CC BY-SA 4.0 (see `models/LICENSE.md`).
- Publisher PDFs (ACM) removed; `literature/README.md` lists abstracts and DOIs.

## Open

- Merge with branch `updates-2026` (endocrine network).
- Release tag.
