# Building the BP3D body model

The finished model is in `models/bp3d/`; you only need this guide to rebuild
or change it. All scripts are in `model-generation/` (Python 3,
`pip install -r model-generation/requirements.txt`). Each script explains its
options with `--help` and its method in the header docstring.

## Input data (not in Git)

From https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html:
`isa_BP3D_4.0_obj_99.zip`, `isa_parts_list_e.txt`, `isa_element_parts.txt`.
The dural sinuses and cerebral veins are missing in this release; they come
from the Anatomography 4.3i download (right side and midline; the left side
is mirrored with `geometry/mirror_obj.py`). Keep these files in a local data
folder outside the repository.

BodyParts3D, (c) The Database Center for Life Science, licensed under CC
Attribution 4.0 International. Cite: N. Mitsuhashi et al., Nucleic Acids
Research 37 (2009), D782-D785.

## Step 1: geometry (`model-generation/geometry/`)

| Script | Output (in `models/bp3d/`) |
|---|---|
| `bp3d_to_bvs.py` (with `skeleton_centerline.py`) | open vessel network `intermediate/vessels.csv` + `_meta.csv` (centre lines by voxel skeleton, diameters) |
| `mirror_obj.py SRC_DIR OUT_DIR` | left-side brain veins from the right-side OBJ files |
| `build_circulation.py --vessels ... --meta ... --element-parts ... --extra ... --out ...` | closed circulation `vessels_closed.csv` + `_meta.csv` + `_report.json` (cleaning, gap fills, capillary transitions, heart, flow direction) |
| `gapfill_diameters.py META` | literature diameters for gap fills of vessels missing in BP3D (edits the meta file) |
| `make_vessel_names.py REPORT.csv ...` | mesh names for the GUI, `bp3d_file_names.csv` |
| `export_organs_all.py` | organ geometry from all OBJ files (documentation, not needed for the simulator) |

Converter options and limitations: [model-generation/README.md](../model-generation/README.md).
The exact command lines of the geometry run of December 2026 are not
recorded in one place; the committed `models/bp3d/` files are the
reference.

## Step 2: hemodynamic parameters (`model-generation/hemodynamics/`)

Verified on 18.12.2026: these commands reproduce the committed files byte by
byte (run from `model-generation/hemodynamics/`, `M=../../models/bp3d`).

```
# ICRP 89 flow groups and target shares
python3 make_flow_groups.py $M/vessels_closed.csv $M/vessels_closed_meta.csv -o $M/flow_icrp89
# transition probabilities: ICRP 89 group shares, d^3 within groups (primary)
python3 make_transitions.py -n 3 --region-targets $M/flow_icrp89_targets.csv \
    --groups $M/flow_icrp89_groups.csv -o $M/vessels_closed_transitions_icrp89_d3.csv \
    $M/vessels_closed.csv $M/vessels_closed_meta.csv
# transition probabilities: region shares of the old model, d^3 (published parameters)
python3 make_transitions.py -n 3 --region-targets $M/region_targets_old95.csv \
    -o $M/vessels_closed_transitions_hybrid_d3.csv $M/vessels_closed.csv $M/vessels_closed_meta.csv
# transit times of all vessels (ICRP 89 blood volumes, velocity threshold law)
python3 icrp_times.py bp3d $M/vessels_closed_transitions_icrp89_d3.csv --velocity threshold \
    -o $M/vessels_closed_times_icrp89_d3_threshold.csv
# diameters for the stream grid
python3 make_diameter_file.py -o $M/vessels_closed_diameters.csv $M/vessels_closed.csv $M/vessels_closed_meta.csv
```

Old model with the same ICRP 89 protocol (`models/old95/`):

```
python3 old95_icrp89.py                                    # -> 95_transitions_icrp89.csv
python3 icrp_times.py old95 ../../models/old95/95_transitions_icrp89.csv \
    -o ../../models/old95/95_times_icrp89_sf.csv
```

Sensitivity variants (other exponents, velocity laws, Monahan organ times)
are in `models/bp3d/variants/`; the header line of each times file names
its parameters. `virtual_transit.py` and `old95_transit.py` compute virtual
organ transit times for the comparison with measurements.

## Step 3: simulator inputs

- `simulator/configs/make_bp3d_configs.py` writes the basic BP3D configs
  (heart vessels and injection vessel from the meta file). The ICRP configs
  were written by hand from these.
- `simulator/evaluation/bvsvis_models.py` regenerates the vessel models of
  the visualizer. Re-run it after every model change.
- After a model change, run the tests (see [getting_started.md](getting_started.md)).
