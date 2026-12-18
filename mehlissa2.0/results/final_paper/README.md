# Final numbers for the letter (state 18.12.2026, branch claude/project-thread-7dbog2)

All values from the current defaults: model commit 5ee8230 plus literature
diameters for gap fills (8e55a08), side capillary beds with the end-artery
diameter (dde3597), old model with head transition corrected (660735e),
skip fix (33662cb), stream offsets scaled to the diameter and random stream
after capillary beds (0da2965). Runs: 10 seeds x 1000 particles x 1800 s
unless noted (results/s16_streams/p1000). Times are whole seconds (1-s steps).

## Model
5630 segments, 4449 nodes, one strongly connected component; 104.3 m explicit
vessels; 933 Kind-2 segments (924 capillary transitions + 9 heart); 332
capillary transitions branch off the side of a continuing artery; 46 gap
fill segments with literature diameters (ICA 5.11 mm, vertebral 3.25,
deep femoral 5.62, internal pudendal 2.4, upper IJV 6.0).

## 2x2: model x parameters
| | old model, published param. | BP3D, published param. | old model, ICRP 89 | BP3D, ICRP 89 (knee law) |
|---|---|---|---|---|
| config | old95 | bp3d_hybrid_d3 | old95_icrp | bp3d_icrp_vk |
| full circulation mean | 36.1 s | 40.8 s | 45.8 s | 48.5 s (target 48.7) |
| full circulation median | 34 s | 36 s | 44 s | 54 s |
| systemic / pulmonary median | 23 / 11 s | 25 / 11 s | 36.5 / 7 s | 46.8 / 7 s |
| circuits through 2 beds (portal) | 0 % | 26.7 % | 0 % | 18.3 % |
| coverage, vessel length, 30 min | 100 % | 86.2 % | 100 % | 90.2 % |
| runtime per run (4 parallel) | 1.1 s | 15.3 s | 1.1 s | 14.9 s |

Region shares of systemic flow follow the parameters only (published:
head 15.9, kidneys 21.2, abdominal 36.7, arms 10.5, pelvis/legs 13.9, trunk
1.8 %; ICRP: 16.1 / 19.6 / 25.3 / 4.5 / 18.5 / 16.0 %, both models within
0.6 points).

Equal particle density (BP3D 9100 particles = 116.8 m / 12.8 m x 1000):
coverage 95.6 % (vessels 95.4 %), mean circulation 48.6 s (`p9100/`).

## Coverage per body region (`region_coverage.png`)
Every region reached in 1-3 s in both models (lung 8 s BP3D / 17 s old).
BP3D length entered after 30 min: kidneys, liver, spleen 100 %, GI 99.4 %,
lung 99.0 %, pelvis 96.1 %, arm L 91.5 %, head/neck 88.2 %, arm R 87.3 %,
legs 85.5-85.7 %, trunk wall 83.5 %; old model 100 % everywhere. At 9100
particles: legs 88.6-90.2 %, trunk wall 91.1 %, head 97 %, rest 100 %.

## Long run (20000 particles = 4 x 5000, 7200 s)
86 of 4697 explicit vessels never entered (2.33 m, 2.2 % of the length),
Poisson expectation from the stationary flow 92.7; these vessels together
expected 34.8 entries (each <= 2.1); diameters <= 2.6 mm (median 1.7 mm).
Observed/expected entries for vessels with >= 50 expected: median 1.004
(P5 0.96, P95 1.05). Rare vessels are a property of the flow split, not a
simulation error (`long_run.json`).

## Circulation time by first capillary bed (`circuit_times.png`)
P5-P95 of the full circulation: old published 28-56 s, old ICRP 25-74 s,
BP3D ICRP 20-85 s (max 146 s; > 100 s: 1.4 %, 91 % of them through the
portal double bed). Median per region BP3D: kidneys 22, head/neck 24,
liver 25, GI 62, spleen 73, arms 64, trunk wall 58, pelvis 64,
thigh 75, lower leg/foot 82 s. The spread follows the ICRP 89 organ times
(blood volume / flow: brain 4.9 s, kidney 5.2 s, muscle/skin/fat 43 s).

## Bolus (5 seeds x 1000 particles, `bolus_dots.png`, first pass <= 80 s)
Organ transit = venous minus arterial peak, uniform / knee / v ~ d:
brain 11 / 12 / 14 s, kidney 7 / 7 / 9 s, leg 53 / 53 / 53 s. Arterial peaks
1-2 s earlier and venous peaks later with v ~ d (aorta 62 cm/s, measured
~20): reason for the knee law.

## Independent checks (`organ_check_vk.json`, virtual indicator transit)
kidney 5.0-5.7 s (CEUS 2.2-9.0), lung CEUS 7.35 s (2.6-9.5), lung MRI mode
7.1 s (5.7-7.1, at the upper limit), brain mean 18.9 s / median 11.4 s
(CEUS 4.2-12.5), intestine 23.6 s (CEUS 2.6-10.9; ICRP organ time vs.
contrast transit, different definitions).

## Changes since the protocol run S11 (for the methods)
1. Skip fix default (a particle following a vessel transfer was skipped; this error was introduced in MEHLISSA 2.0 and does not occur in BVS or in the ns-3 version of MEHLISSA).
2. Stream factor correction 1/0.916 in the ICRP calibration.
3. Velocity law with knee (plateau from ICRP section times, capillary anchor
   1.5 mm/s at 10 um, Butti 1975).
4. Gap fills for vessels missing in BP3D get literature diameters.
5. Side capillary beds get the median end-artery diameter of their region.
6. Old model: head compartment drains 50/50 into both IJVs (was 100 % left).
7. Stream grid 0.8 x vessel diameter; random stream after Kind-2 segments.
