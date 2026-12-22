# Parameter protocol based on ICRP Publication 89

This document describes how flows and transit times of both body models are
derived from ICRP 89, and records the first run under this protocol ("protocol
run", 17.12.2026). The final numbers of the letter are **not** here but in
[results/final/README.md](results/final/README.md). They use the same ICRP 89
inputs with the later changes listed in section 7.

Paths are relative to the repository root. Protocol accepted and inputs frozen
on 17.12.2026 (configs and times: commit 05bdd0e).

## 1. Protocol

1. **Inputs only from ICRP 89, identical for both models.** Reference adult
   male (ICRP Publication 89, 2002): blood 5600 g (5283 ml), cardiac output
   (CO) 6.5 l/min.
   - flow share per organ: Table 2.40
   - blood distribution: Table 2.13
   - regional blood volumes: Table 2.14
   - organ masses for the trunk shares: Table 2.8
   - segment masses: Plagenhoef et al. 1983 (not from ICRP 89)
2. **Check against independent measurements.** Monahan et al. 2024 (organ
   transit, contrast-enhanced ultrasound, CEUS), Skrok et al. 2012 (pulmonary
   transit, MRI) and measured arterial flows. Agreement and deviations are
   reported; parameters are not tuned to them.
3. **Sensitivity instead of fitting.** Additional variants:
   - old model with its published parameters
   - "Monahan" variant (organ times of brain, intestine and kidney from the
     measured ranges)
   - gamma = 2.7
   - alpha = 2
   - d^2 instead of d^3 within the groups
4. **Main statements ordered by robustness** (section 5).
5. **One clean run**: 10 seeds x 1800 s with the skip fix.

## 2. Methods

### 2.1 Models

- **Old model:** 95 segments (`models/old95/95_vasculature.csv`), 25 of them
  organ segments (Kind 2). `simulator/configs/transport_old95.cfg` holds the
  published parameters; the regression test (`simulator/tests/regression`)
  reproduces the published output byte for byte with the published transitions
  and the legacy flags.
- **BP3D model:** `models/bp3d/vessels_closed.csv`.
  - Protocol run: 5630 segments, 4449 nodes, one strongly connected component
    (model commit 5ee8230). Since the rebuild of 22.12.2026: 5636 segments,
    4453 nodes, see [CHANGES_rebuild_acoa.md](CHANGES_rebuild_acoa.md).
  - 116.8 m length in the simulation, including the pseudo lengths of the
    capillary transitions and the heart.
  - 933 Kind-2 segments (924 capillary transitions, 9 heart segments).

### 2.2 Extensions of MEHLISSA

| Commit | Content |
|---|---|
| cb4b164 | decimal coordinates, validation of the input |
| ab7ac86 | any number of successors; transition file `from_id,to_id,probability` |
| 56f09e0 | 3D movement along the segments |
| f6bb9c8 | `--config`, `--heartVessels`, `--heartTransitTime`, `--kind2TransitTime` |
| 25a3057 | `--seed` takes effect (before, the generator was shadowed and every run was identical) |
| 3127e86 | `--flowLog`: half circuits, first entries per segment |
| 263982c | skip fix, see 2.6 |
| 03fbacb | `--transitTimeFile`: transit time per segment from a CSV file |

The output format (`simFile`) is unchanged.

### 2.3 Flow distribution (transition probabilities)

- **BP3D.** Each first systemic capillary transition belongs to one ICRP group:
  - organs: brain, thyroid, coronary, kidneys, liver (arterial), spleen,
    pancreas, stomach/oesophagus, small intestine, large intestine,
    gonads/bladder
  - somatic groups per body segment and side
  - scripts and files: `model-generation/hemodynamics/make_flow_groups.py`,
    `models/bp3d/flow_icrp89_{groups,targets}.csv`
- **Within a group** the flow is split by d^3 (Murray; sensitivity: d^2),
  `make_transitions.py --groups`. Files:
  `models/bp3d/vessels_closed_transitions_icrp89_d3.csv` and
  `models/bp3d/variants/vessels_closed_transitions_icrp89_d2.csv`.
- **Old model, ICRP variant.** The organ shares are set to ICRP 89
  (`model-generation/hemodynamics/old95_icrp89.py`,
  `models/old95/95_transitions_icrp89.csv`). Largest changes against the
  published shares: spleen 10.5 -> 3 %, liver 10.5 -> 6.5 %, chest and back
  1.8 -> 16.1 %, kidneys 21 -> 19.3 %.

### 2.4 ICRP tissues without a vessel of their own

ICRP 89 lists tissues that no vessel of the models supplies by name. They are
not dropped: flow and blood volume are assigned to existing capillary beds, so
that both sum to the ICRP totals.

| ICRP tissue | flow, % of CO (Table 2.40) | blood volume, % (Table 2.14) | assigned to |
|---|---|---|---|
| skeletal muscle | 17 | 14 | somatic beds |
| adipose tissue (fat) | 5 | 5 | somatic beds |
| skeleton | 5 | 7 | somatic beds |
| skin | 5 | 3 | somatic beds |
| lymph nodes | 1.7 | 0.2 | somatic beds |
| all other tissues | 1.39 | 1.92 | somatic beds |
| **somatic pool** | **35.09** | **31.12** | |
| bronchial | 2.5 | 2 | thorax wall (no bronchial arteries in BP3D) |
| adrenals | 0.3 | 0.06 | kidneys |

- **Flow (ASSUMPTION).** The somatic pool is spread over the body segments in
  proportion to their somatic mass: segment mass (Plagenhoef et al. 1983, times
  73 kg) minus the masses of the organs inside the segment (Table 2.8). Left
  and right get equal shares.
- **Blood volume and time.** The pool is treated as one well-mixed tissue, so
  every somatic bed gets the same mean time
  T = 31.12 % / 35.09 % x 48.8 s = 43.2 s.
- **Consequence.** Muscle, fat, skin and bone cannot be told apart. A segment
  with much fat gets the same flow per mass as a muscular one, although resting
  flow and blood content per gram differ between these tissues.
- **Portal organs.** The liver flow of 25.5 % consists of 6.5 % arterial flow
  and 19 % portal flow. The portal part is not an input; it results from the
  beds of stomach, intestine, spleen and pancreas that drain into the portal
  vein.

### 2.5 Transit times (central volume principle T = V/Q)

Script: `model-generation/hemodynamics/icrp_times.py`.

**Section times** (Table 2.13; T_total = 5283 ml / 108.3 ml/s = 48.8 s):

| Section | share of the blood volume | time per circulation |
|---|---|---|
| aorta and large arteries | 6 % | 2.93 s |
| large veins | 18 % | 8.78 s |
| lung (vessels and capillaries) | 10.5 % | 5.12 s |
| heart chambers | 9 % | 4.39 s |
| organs and tissues (rest) | 56.5 % | T_g per organ |

**Organ time:** T_g = blood volume share (Table 2.14) / flow share (Table 2.40)
x 48.8 s:

| Organ | T_g |
|---|---|
| thyroid | 1.95 s |
| brain | 4.88 s |
| kidney | 5.21 s |
| coronary | 12.2 s |
| small intestine | 18.5 s |
| liver | 19.1 s |
| spleen | 22.8 s |
| large intestine | 26.8 s |
| pancreas | 29.3 s |
| thorax wall | 42.1 s |
| somatic | 43.2 s |
| stomach/oesophagus | 48.8 s |

**Implementation per model.** pi is the stationary flux of the transition
model per pass of the left heart pump.

- Arteries: one velocity v_A = sum(pi L) / 2.93 s.
- Veins including the portal vein: v_V = sum(pi L) / 8.78 s.
- Pulmonary vessels: v_A and v_V; the lung capillaries get the rest of 5.12 s.
- Heart: 4.39 s divided by the number of heart segments per circulation.
- BP3D capillary transitions: t_v = 0.5 s + k_g S_v.
  - S_v is the travel time through a symmetric Murray tree between the entry
    and exit diameters (`make_kind2_times.side_time`, exponents gamma = 3,
    alpha = 1, capillary 10 um).
  - k_g is set per group so that the flow-weighted mean equals T_g.
  - Lung: floor 0.75 s instead of 0.5 s (Nunn 1993).

**Calibration result of the protocol run:**

| | old model | BP3D |
|---|---|---|
| v_A | 18.6 cm/s | 19.3 cm/s |
| v_V | 4.6 cm/s | 5.8 cm/s |
| heart, per segment | 2.25 s | 1.10 s |
| sum per circulation | 43.9 s | 48.7 s |

- Arteries are about 3.3 to 4 times faster than veins in both models.
- **Why the old model reaches only 43.9 s:** it has no portal system. Blood from
  the intestine and the spleen does not pass the liver a second time, so about
  4.8 s of organ time are missing. This is a structural difference, not a
  calibration error.
- **Monahan variant:** brain 8.35 s, intestine 6.75 s, kidney 5.6 s (centres of
  the measured ranges) instead of the ICRP values. Sum: BP3D 47.2 s, old model
  42.5 s.

### 2.6 Skip error

- **Error:** in `BloodVessel::TranslatePosition`, after a particle changed the
  vessel, the next particle of the same stream was not moved in that time step.
- **Effect:** the speed depended on the particle density. Example: old model,
  1000 particles, systemic half circuit 27 s instead of 22 s.
- **Fix:** used in all runs of the protocol (then `--fixSkip 1`). It is the
  default now; `--legacySkip 1` restores the old behaviour.

## 3. Protocol run

- 10 seeds x 1800 s, 1000 particles in all variants (equal dose); BP3D main
  variant also with 8200 particles (approximately equal density).
- Results, organ checks and figures are in the Git history at commit 53699a9
  (`mehlissa2.0/results/s11_protocol/`). Raw flow logs are not in Git.
- Configs in `simulator/configs/`: `transport_old95.cfg`; all others in
  `simulator/configs/variants/`.

| Variant (`transport_*.cfg`) | circulation mean [s] | circulation median [s] | lung pump to pump, median [s] | through portal system [%] | coverage, length, 1800 s [%] |
|---|---|---|---|---|---|
| old95 (published) | 35.9 | 34.0 | 10.9 | 0 | 97.7 |
| old95_icrpT | 49.8 | 46.1 | 8.0 | 0 | 97.7 |
| old95_monahanT | 48.1 | 40.7 | 8.0 | 0 | 97.7 |
| **bp3d_icrpT_d3 (main)** | **52.7** | **52.5** | **8.0** | **18.5** | **87.3** (8200 particles: 94.4) |
| bp3d_icrpT_d2 | 52.7 | 51.0 | 8.0 | 18.3 | 90.6 |
| bp3d_icrpT_g27 | 52.6 | 53.8 | 8.0 | 18.5 | 87.5 |
| bp3d_icrpT_a2 | 52.5 | 43.5 | 8.0 | 18.6 | 86.9 |
| bp3d_monahanT_d3 | 51.1 | 45.5 | 8.0 | 18.5 | 87.5 |

- SD over the seeds: means <= 0.2 s, coverage <= 0.7 percentage points.
- The median of the circulation time is unstable because the distribution has
  several peaks (portal double bed). Use the mean.

**Shares per region** (systemic half circuits by first capillary bed, %):

| | head/neck | kidneys | abdominal organs | arms | pelvis/legs | trunk wall/heart |
|---|---|---|---|---|---|---|
| old, published | 15.8 | 21.1 | 37.0 | 10.5 | 13.9 | 1.7 |
| old, ICRP | 16.1 | 19.7 | 25.5 | 4.6 | 18.2 | 15.9 |
| BP3D, ICRP, d^3 | 16.1 | 19.7 | 25.0 | 4.5 | 18.6 | 16.1 |

All BP3D variants lie within +-0.3 percentage points of the ICRP values.

## 4. Independent check (not used for calibration)

**Organ transit**, virtual indicator (`virtual_transit.py --times`). Monahan is
compared via the mean, Skrok via the peak.

| Measurement | measured range | BP3D main | span of the variants | result |
|---|---|---|---|---|
| kidney R/L (Monahan, renal artery to renal vein) | 2.2-9.0 s | 6.4 / 5.7 s | 5.4-6.9 s | in range |
| lung CEUS (Monahan, RV to LV) | 2.6-9.5 s | 8.0 s | 8.0 s | in range |
| lung MRI (Skrok, peak RV to LV, median 6.4, IQR) | 5.7-7.1 s | 7.9 s | 7.6-8.1 s | about 0.8 s too long |
| brain (Monahan, ICA to internal jugular vein) | 4.2-12.5 s | mean 24.3 s, median 13.1 s | 24-27 s | too long |
| intestine (Monahan, SMA to portal vein) | 2.6-10.9 s | 27.1 s | 13.2 s (Monahan variant) to 27.9 s | too long |

**Possible reasons for the deviations** (assumptions, not fully tested):

- **Different definitions.** The ICRP time V/Q is the mean residence time in the
  whole blood volume of an organ. CEUS follows a bolus between two sites. The
  gap is largest for the intestine (ICRP 18.5-26.8 s, measured <= 10.9 s).
- **Brain.** The path runs through about 31 cm of sinuses at the uniform venous
  velocity of 5.8 cm/s, and part of the ICA flow goes to somatic head groups
  with T = 43 s.
- **Intestine.** Even with the measured organ times 13 s remain, because the
  portal paths are slow at v_V.

**Flows** (BP3D, ICRP, d^3; flow = pi x CO):

| Vessel | model | measurement | result |
|---|---|---|---|
| renal arteries | 554 / 600 ml/min | 413 +- 122 ml/min (Keegan 2015) | rather high; the ICRP renal share of 19 % lies above single MRI measurements |
| liver, total | 25.2 % of CO | 25.5 % (ICRP) | agrees |
| internal carotid artery | 396 / 463 ml/min | about 216 ml/min (Oktar 2006) | too high |
| superior mesenteric artery | 266 ml/min | - | too low: only 3 small-intestine transitions in the model |

## 5. Main statements by robustness

1. **Very robust.** Only the anatomical model contains the portal double bed.
   18.3-18.6 % of the systemic circuits pass two capillary beds in all BP3D
   variants, which matches the ICRP portal share (about 19 % of CO); 0 % in the
   old model.
2. **Robust.** At equal dose, particles reach a smaller part of the vessel tree
   within 30 min: 87-91 % of the length in BP3D, 97.7 % in the old model; 94 %
   at 8200 particles. Many small, poorly perfused branches cause this.
3. **Robust, but follows from the inputs.** With identical ICRP inputs both
   models distribute the flow equally over the regions (+-0.5 percentage
   points). Differences to the published shares come from the parameters, not
   from the anatomy.
4. **Mean robust.** Mean circulation time BP3D 51-53 s, old model with ICRP
   48-50 s, ICRP target 48.8 s. The difference of about 3 s is structural
   (portal system). The median varies between 43 and 54 s.
5. **Not robust, report only as a check.** Organ transit of brain and intestine
   (section 4).

## 6. Limitations

- **Circulation time about 8 % too long in the protocol run** (52.7 instead of
  48.7 s; old model 49.8 instead of 43.9 s): the calibration used the base
  velocity, while MEHLISSA moves particles in 21 streams with the factors
  1.00/0.99/0.86 (mean 0.92, from BVS), and time steps are 1 s. Corrected
  later, see section 7.
- **Time resolution 1 s:** the pump-to-pump lung time is quantised to 8.0 s.
- **Old model:** no portal system. Vessel 9 had no transitions, so vein 83 was
  never visited (corrected later).
- **BP3D model:** meshes thinner than reference values, capillary transitions
  are geometric and not real capillary beds, left cerebral veins mirrored, some
  vessels missing (deep femoral artery, internal pudendal artery, deep cerebral
  veins).
- **Flows within a region** follow only d^3 or d^2. The ICA is too high and the
  SMA too low; left/right differences come from the mesh geometry.
- **Somatic tissues** are pooled (section 2.4).
- **One velocity per vessel type** in the explicit vessels (changed later).
- **Reference person:** ICRP male (176 cm, 73 kg) against the BP3D volunteer
  (173 cm, 65 kg); the geometry is not scaled.

## 7. Changes after the protocol run

The results of the protocol run led to the following changes before the final
runs. The ICRP 89 inputs stayed the same. Details and effects are in
[results/final/README.md](results/final/README.md) and `results/sensitivity/`.

1. The skip fix became the default.
2. The calibration divides by the mean stream factor (0.916).
3. Velocity threshold law instead of one velocity per vessel type.
4. Literature diameters for gap fills.
5. Side capillary beds get the median end-artery diameter of their region.
6. Old model: the head compartment drains 50/50 into both internal jugular
   veins.
7. Stream grid scaled to the vessel diameter; random stream after a capillary
   bed.
8. Model rebuild with two more vessels (22.12.2026).

## 8. Literature

- ICRP Publication 89 (2002), Basic anatomical and physiological data for use in
  radiological protection: reference values. Tables 2.8, 2.13, 2.14, 2.39, 2.40.
- Monahan et al., Ultrasound Q 40:e00687 (2024), PMC11410340.
- Skrok et al., Radiology 263:678 (2012), PMC3359516.
- Plagenhoef et al., Res Q Exerc Sport 54:169 (1983).
- Nunn, Applied Respiratory Physiology (1993); 0.75 s lung capillary, cited via
  BioNumbers 101731.
- Murray, PNAS 12:207 (1926).
- Keegan et al., JCMR 17:58 (2015), renal artery (details not yet checked
  against the original).
- Oktar et al., AJNR 27:363 (2006), ICA (details not yet checked against the
  original).
- Geyer et al., NANOCOM 2018 (BloodVoyagerS); Wendt and Fischer, NANOCOM 2020
  (MEHLISSA).
