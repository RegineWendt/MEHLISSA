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
| `PROTOCOL_icrp89.md` | fixed parameter protocol (ICRP 89), accepted 17.12.2026; ICRP tissues without own vessels in section 2.4 |
| `results/final/` | **final numbers and figures of the letter**, see its `README.md` |
| `results/main_runs/` | 2x2 runs (model x parameters), 10 seeds x 1000 particles x 1800 s, flow-log summaries |
| `CHANGES_rebuild_acoa.md` | model rebuild of 22.12.2026 (two more vessels), old vs. new numbers |
| `results/sensitivity/velocity_law/` | velocity law: uniform vs. v ~ d vs. threshold (called "knee" in the stored files) |
| `results/sensitivity/gap_fill_diameters/` | gap fills with literature diameters, region coverage, bolus arrival |
| `results/sensitivity/side_transitions/` | side capillary beds with end-artery diameter |

The sensitivity folders are development steps on the earlier model (5630
segments, before the rebuild of 22.12.2026); `results/final/` and
`results/main_runs/` are on the current model.

The scenario configs are in `simulator/configs/` (they are generic and used by
the GUI as well). Configs of this study: `transport_old95`,
`transport_bp3d_hybrid_d3` (published parameters), `transport_old95_icrp`,
`transport_bp3d_icrp_vk` (ICRP 89, primary); robustness (in
`simulator/configs/variants/`): `transport_bp3d_icrp_vk_{g27,a2,d2}`,
`transport_bp3d_monahan_vk`. The analysis scripts find a config in either folder.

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

Intermediate development results are in the Git history at commit 53699a9
(`mehlissa2.0/results/`): early comparisons (`s8*`), calibration (`s9_calibration`,
`s10_icrp_times`), protocol run (`s11_protocol`), circulation times per region (`s15*`).

## License

Result data in this folder: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/); scripts: GNU GPL v2 (repository root).
