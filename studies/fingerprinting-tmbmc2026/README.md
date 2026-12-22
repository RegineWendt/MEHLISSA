# Study: proteome fingerprinting in MEHLISSA 2.0 (TMBMC 2026 scenario)

Re-check of the localization scenario of R. Wendt, F.-L. Lau, L. Unger,
S. Fischer, "Proteome Fingerprinting: Localization of Nanobots in the
Cardiovascular System", IEEE T-MBMC 12, 2026, doi:10.1109/TMBMC.2026.3745263
(Table V; simulated with the ns-3 version BVS, one run per setting,
evaluated with a MATLAB script).

Questions: (1) does MEHLISSA 2.0 reproduce Table V, (2) what do the bug
fixes of MEHLISSA 2.0 change, (3) how does the scenario behave in the
BodyParts3D model.

## Scenario
1000 nanolocators and 1000 or 10 000 nanocollectors (no plain particles),
injected into a left arm vein (old model vessel 64, BP3D 1370 = peripheral
end of the left cephalic vein); 9 fingerprint tissues with the formation
times of Table V; readout at the left wrist (old model vessel 33
'Left hand', BP3D: 17 capillary beds of the left hand); 5 h (1000 NC) or
3 h (10 000 NC); 10 seeds per variant. Metrics: first tile release per
tissue (localization), first arrival of a loaded collector at the wrist
(capture), locators still loaded after 1/2/3/5 h.

## Variants (`run_fingerprinting.sh`)
| Key | Model, settings |
|---|---|
| P | old model, ns-3 behaviour: published transitions, `--legacyStreams 1`, no skip bug |
| S | P + skip bug of early MEHLISSA 2.0 (`--legacySkip 1`) |
| P9 | P + vessel-9 fix (`95_transitions.csv`) |
| PSt | P + random stream after Kind-2 |
| N | all fixes up to 18.12.2026, step-boundary check (`--legacyFingerprintCheck 1`) |
| NF | all fixes incl. pass-through check (current default) |
| NFT | NF + tissues of Table IV (`95_fingerprints_tissues.csv`: heart 58+2, pelvis 47+51) |
| OIT | NFT with the ICRP 89 protocol (`transport_old95_icrp.cfg`) |
| B | BP3D, ICRP 89 protocol, heart = coronary capillary beds |
| BC | as B, heart = heart chambers (as in the old model) |

The BP3D tissues are made by `model-generation/fingerprints/make_bp3d_fingerprints.py`
(assumptions in its docstring).

## Reproduce
```
cd simulator/src && cmake . && make     # builds simulator/bin/Mehlissa
studies/fingerprinting-tmbmc2026/run_fingerprinting.sh 4
python3 studies/fingerprinting-tmbmc2026/analysis/fingerprint_summary.py \
    simulator/run/fingerprinting studies/fingerprinting-tmbmc2026/results
```
200 runs, about 1.5 h on 4 cores. The event logs are not kept in Git.

## Results (`results/`)

The BP3D variants (B, BC) in `results/` were computed on the first BP3D
model (5630 segments, before the rebuild of 22.12.2026; injection vessel
1369 there). The tissue files and the wrist readout are regenerated for the
current model; rerun B and BC to update them (old-model variants unchanged).
`fingerprint_runs.csv` (one row per run), `fingerprint_medians.csv`,
`fig_old95_bugfixes.png`, `fig_old95_vs_bp3d.png`.
Note: variants P, S, P9, PSt, N were run with the binary before the
pass-through check existed (identical to `--legacyFingerprintCheck 1`).
