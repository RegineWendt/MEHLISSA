# Study: BP3D whole-body model vs. old 95-vessel model (MolCom 2027 letter)

Comparison of particle transport in the old MEHLISSA body model (95
segments) and the new BodyParts3D-based model, with identical parameters,
seeds and metrics. The letter itself is kept in a separate (private)
repository; it refers to a tagged state of this repository.

## Contents

| Path | What |
|---|---|
| `run_all.sh` | reproduces all simulation runs of the letter (raw logs, not in Git) |
| `analysis/run_comparison.sh` | runs several configs x seeds in parallel, writes `manifest.txt` |
| `analysis/` | figure and analysis scripts used only for this study |
| `PROTOCOL_icrp89.md` | fixed parameter protocol (ICRP 89), accepted 17.12.2026 (German) |
| `results/final/` | **final numbers and figures of the letter**, see its `README.md` |
| `results/main_runs/` | 2x2 runs (model x parameters), 10 seeds x 1000 particles x 1800 s, flow-log summaries |
| `results/sensitivity/velocity_law/` | velocity law: uniform vs. v ~ d vs. knee |
| `results/sensitivity/gap_fill_diameters/` | gap fills with literature diameters, region coverage, bolus arrival |
| `results/sensitivity/side_transitions/` | side capillary beds with end-artery diameter |

The scenario configs are in `simulator/configs/` (they are generic and used by
the GUI as well). Configs of this study: `transport_old95`,
`transport_bp3d_hybrid_d3` (published parameters), `transport_old95_icrp`,
`transport_bp3d_icrp_vk` (ICRP 89, primary); robustness:
`transport_bp3d_icrp_vk_{g27,a2,d2}`, `transport_bp3d_monahan_vk`.

## Reproduce

```
cd simulator/src && cmake . && make          # builds simulator/bin/Mehlissa
cd ../..
studies/molcom2027-bp3d-vs-old95/run_all.sh /path/outside/repo/runs main
```

The flow-log summaries in `results/main_runs/p1000/` were re-created
bit-identically from the restructured repository (18.12.2026). The
evaluation steps per number and figure are listed in `results/final/README.md`.

## Raw data

Raw output (particle positions, flow logs, event logs) is not in Git because
of its size. It is kept locally and must be archived together with the
release (planned: Zenodo, DOI cited in the letter). Each run can be repeated
from config + seed (`manifest.txt` in each result folder names the commit).

## Old paths (before the restructuring of 18.12.2026)

| old | new |
|---|---|
| `mehlissa2.0/` | `simulator/` |
| `mehlissa2.0/data/` | `models/old95/` |
| `bp3d_import/model/` | `models/bp3d/` (main files), `models/bp3d/variants/`, `models/bp3d/intermediate/` |
| `bp3d_import/*.py` | `model-generation/geometry/`, `model-generation/hemodynamics/` |
| `mehlissa2.0/tools/` (general) | `simulator/evaluation/` |
| `mehlissa2.0/tools/` (ICRP times, old-model parameters) | `model-generation/hemodynamics/` |
| `mehlissa2.0/tools/` (study figures, run script) | `studies/molcom2027-bp3d-vs-old95/analysis/` |
| `mehlissa2.0/results/final_paper/` | `results/final/` |
| `mehlissa2.0/results/s16_streams/` | `results/main_runs/` |
| `mehlissa2.0/results/s12_vd`, `s13_gapfill`, `s14_side` | `results/sensitivity/...` |
| `mehlissa2.0/results/s8` ... `s11`, `s15` | removed; still in the Git history at commit 53699a9 |
