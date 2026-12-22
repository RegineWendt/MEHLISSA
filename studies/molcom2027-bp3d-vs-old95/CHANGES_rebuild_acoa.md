# Rebuild of 22.12.2026: anterior communicating artery and LAD diagonal branch

The first BP3D model (5630 segments, model commit 5ee8230/8e55a08) lacked two
meshes of BodyParts3D 4.0: the anterior communicating artery (FJ1655) and a
diagonal branch of the left anterior descending coronary artery (FJ2634).
The converter run on all 2234 OBJ files includes both. Everything derived
from the model was regenerated with the same commands (checked byte by byte
on the old model first) and all study runs were repeated with the same
seeds. The old model is unchanged and reproduces its results bit for bit.

Vessel IDs above 4 shift by up to 6: heart 4072-4080 -> 4076-4084 (left pump
4080 -> 4084, right pump 4075 -> 4079), aorta ascendens 2426 -> 2428, left
arm vein for the fingerprinting study 1369 -> 1370. Stored results of the
earlier model are in the Git history (commit 938232a).

The model has one flow direction in the anterior communicating artery (from
the left to the right anterior cerebral artery; at its branch point it gets
23 % of the flow by d^3, about 0.24 % of the flow of the aorta
ascendens); physiologically it carries little flow and acts as a
collateral.

| | before (5630) | after (5636) |
|---|---|---|
| segments / nodes | 5630 / 4449 | 5636 / 4453 |
| explicit vessels, length | 4697, 104.3 m | 4703, 104.4 m |
| Kind-2 (capillary + heart), side transitions | 933 (924 + 9), 332 | unchanged |
| velocity threshold diameter (art./ven.) | 1.35 / 0.40 mm | 1.36 / 0.40 mm |
| 2x2, BP3D published param.: mean circulation, portal, coverage | 40.8 s, 26.7 %, 86.2 % | 41.0 s, 26.8 %, 86.7 % |
| 2x2, BP3D ICRP: mean / median circulation | 48.5 / 54 s | 48.5 / 54 s |
| 2x2, BP3D ICRP: portal, coverage | 18.3 %, 90.2 % | 18.2 %, 90.2 % |
| 9100 particles: coverage, mean circulation | 95.6 %, 48.6 s | 95.6 %, 48.5 s |
| BP3D ICRP circulation P5-P95, > 100 s | 20-85 s, 1.4 % | 20-84 s, 1.2 % |
| head/neck coverage after 30 min | 88.2 % | 89.3 % |
| long run (20000 x 7200 s): never entered / Poisson expectation | 86 / 92.7 (2.33 m) | 99 / 94.9 (2.56 m) |
| organ transit brain (mean / median, R ICA -> R IJV) | 18.9 / 11.4 s | 17.1 / 12.1 s |
| organ transit brain, walks reaching the R IJV | 13044 of 20000 | 17581 of 20000 |
| intestine, kidney R/L, lung CEUS/MRI | 23.6, 5.7/5.0, 7.35/7.1 s | unchanged |
| bolus organ transit brain / kidney / leg (threshold law) | 12 / 7 / 53 s | 13 / 7 / 51 s |
| robustness span: circulation, portal, coverage | 47.1-48.6 s, 18.2-18.3 %, 90.2-92.7 % | 47.1-48.6 s, 18.2-18.4 %, 90.1-92.8 % |
| robustness span: brain transit | 18.6-21.4 s | 17.1-20.2 s |

The only change beyond seed noise is the brain transit: with the anterior
communicating artery, more walks from the right internal carotid artery
reach the right internal jugular vein, and the mean transit gets shorter.
The long-run count of never-entered vessels is now computed by
`analysis/long_run.py` (before: ad hoc); observed and expected agree in
both models (86 vs 92.7, 99 vs 94.9).

Not repeated: `results/sensitivity/` documents development steps on the
earlier model (velocity laws, gap-fill diameters, side transitions) and
stays as it is.
