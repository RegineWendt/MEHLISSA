# Literature diameters for gap fills, coverage per region, bolus as arrival times

Commit of the inputs: see `p1000/manifest.txt`. Raw logs (half circuits,
bolus event logs) are not in Git: `s13_rohdaten.tgz` (md5 ccd337ef…), split
into 20 MB parts in the project files and in `claude_runs/mehlissa_runs/`.

## 1. Gap fills with literature diameters (18.12.2026)

A gap fill that replaces a vessel missing in BodyParts3D used to inherit the
diameter of the BP3D vessel it leads to. Now `model-generation/geometry/gapfill_diameters.py`
sets the literature value of the missing vessel (46 segments, all gap fills
of the model):

| gap fill stands for | before | now | source |
|---|---|---|---|
| internal carotid a. (cervical) | 0.37 cm | 0.51 cm | Krejza et al. 2006, Stroke 37:1103 (men) |
| vertebral a. (V1/V2) | 0.30 | 0.33 | Nemati et al. 2009, Cardiovasc Ultrasound 7:2 |
| deep femoral a. (femoral -> LCFA) | 0.17 | 0.56 | Acta Chir Belg 2023;123:509, PMID 35727119 (authors to be checked) |
| internal pudendal a. (int. iliac -> dorsal a. of penis) | 0.2 | 0.24 | Selvaggi et al. 2022, J Plast Surg Hand Surg 56:63 |
| upper internal jugular v. (-> sigmoid sinus) | 0.4 | 0.60 | Laganà et al. 2022, Biosensors 12 (28.7 mm²) |

All transition files (`vessels_closed_transitions_{d3,d2,hybrid_d3,hybrid_d2,icrp89_d3,icrp89_d2}.csv`)
and transit-time files were regenerated. ICRP group shares stay exact (hybrid).

Flow (stationary, ml/min at CO 6.5 l/min, icrp89_d3):

| vessel | before | now |
|---|---|---|
| deep femoral gap fill L / R | 0.5 / 2.5 | 15 / 55 |
| ICA gap fill R / L | 396 / 463 | 387 / 452 |
| vertebral gap fill R / L | 54 / 22 | 69 / 28 |
| internal pudendal gap fill L / R | 25 / 12 | 37 / 13 |

The deep femoral artery still carries little: with d³ alone the femoral
bifurcation sends 12 % into it, but 91 % of the flow behind it ends in beds
of the ICRP group "pelvis" (the BP3D branches of the lateral circumflex
femoral artery run to the hip), and the hybrid rule scales that group down.
The trunk and the perforating arteries of the deep femoral artery are not in
BP3D 4.0, so the thigh muscles are fed from the femoral artery instead. This
stays a limitation of the model.

## 2. 2x2 and velocity laws on the new model (10 seeds x 1000 particles x 1800 s)

| run | full circuit mean | portal passage | coverage (length) |
|---|---|---|---|
| old, published parameters (vessel 9 corrected) | 35.9 s | 0 % | 100 % |
| old, ICRP (vessel 9 corrected) | 45.6 s | 0 % | 100 % |
| BP3D, published parameters (hybrid_d3) | 39.9 s | 26.7 % | 84.3 % |
| BP3D, ICRP, uniform v | 48.3 s | 18.4 % | 88.9 % |
| BP3D, ICRP, threshold law (standard) | 48.3 s | 18.4 % | 88.8 % |
| BP3D, ICRP, v ∝ d | 48.4 s | 18.6 % | 89.1 % |

Calibration target 48.7 s. Compared with `../velocity_law` (before the gap-fill change) all
numbers move by less than 1.2 percentage points / 0.1 s.

## 3. Coverage on the same coarse grid (`simulator/evaluation/region_coverage.py`)

Both models mapped to 13 body regions (old: by segment name; BP3D: by the
flow-weighted destination / origin of each vessel, >= 50 % rule, else
"central"). Every region is reached in both models within 1–3 s (lung 8 s
BP3D, 17 s old). Differences are inside the regions: share of the region's
vessel length entered after 30 min and time to 50 %, see
`p1000/region_coverage.{csv,png}`.

## Correction of the old model (18.12.2026)

In the published old model the head organ (vessel 9) has no line in the
transition file (also in the ns-3 version, `transitions95.csv`), so all
particles leave the head through the left internal jugular vein (81) and the
right one (83) is never used. `models/old95/95_transitions.csv` now has `9,0.5,0.5`
(ASSUMPTION: symmetric drainage); the unchanged file is
`models/old95/95_transitions_published.csv` (used by the regression tests). The ICRP
variant `95_transitions_icrp89.csv` was regenerated (`9,81,0.5` / `9,83,0.5`).
Effect: coverage 97.7 -> 100 %, circulation times unchanged (±0.1 s).
Paper sentence: "In the old model, the missing transition of the head
compartment (all blood drained through the left internal jugular vein) was
corrected to a symmetric split."

## 4. Bolus as arrival times (`simulator/evaluation/bolus_arrival.py`, `bolus_dots.png`)

Instead of the arrival curves: first arrival and peak of the first pass per
site and velocity law; organ transit = venous minus arterial peak
(`bolus_transit.json`): brain 11 / 11 / 15 s, kidney 5 / 5 / 10 s, leg
21 / 24 / – s (uniform / threshold / v ∝ d; with v ∝ d no first pass reaches the
left femoral vein within 40 s).
