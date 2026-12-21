# Legacy

Earlier versions and files that are kept for reference. Nothing in this
folder is maintained or used by the current simulator (`simulator/`) or the
model generation (`model-generation/`).

| Path | What |
|---|---|
| `mehlissa-ns3/` | MEHLISSA 1.x / BloodVoyagerS as an ns-3 module (Wendt & Fischer 2020; Geyer et al. 2018) |
| `README_ns3.adoc` | the former repository README of the ns-3 version |
| `bodymodels/` | earlier body model variants (male/female, 8-column CSV; MEHLISSA 2.0 does not read this format) |
| `Images/` | layout figure of the endocrine vessel table (`endocrine_avs_layout.png`) |
| `fingerprint.csv` | fingerprint times per organ vessel of an earlier version (now `models/old95/95_fingerprints.csv`) |
| `vasculature_transitions_endocrine_avs.csv` | vessel/transition table with endocrine extensions (removed from the root on 25.11.2026, kept here) |
| `bp3d_first_converter/` | first BodyParts3D converter attempt (November 2026) with its outputs; superseded by `model-generation/geometry/` |

The current body models are in `models/`, the old 95-segment model as
`models/old95/`.
