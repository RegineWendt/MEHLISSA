# Building the BP3D body model

The finished model is in `models/bp3d/`; you only need this guide to rebuild
or change it. All scripts are in `model-generation/` (Python 3,
`pip install -r model-generation/requirements.txt`). Each script explains its
options with `--help` and its method in the header docstring.

## Input data

From https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html:
`isa_BP3D_4.0_obj_99.zip` (not in Git). The name lists
`isa_parts_list_e.txt` and `isa_element_parts.txt` of the same download are in
`model-generation/data/`.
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
| `gapfill_diameters.py` | literature diameters for gap fills of vessels missing in BP3D (called by `build_circulation.py`; can also patch a meta file) |
| `make_vessel_names.py REPORT.csv ...` | mesh names for the GUI, `bp3d_file_names.csv` |
| `export_organs_all.py` | organ geometry from all OBJ files (documentation, not needed for the simulator) |

Converter options and limitations: [model-generation/README.md](../model-generation/README.md).

Commands (run from `model-generation/geometry/`; `D` = local data folder with
the BP3D OBJ files and the 4.3i download, `L=../data`
for `isa_parts_list_e.txt` and `isa_element_parts.txt`, `M=../../models/bp3d`):

```
# skeleton cache (optional, parallel; otherwise computed on the fly)
python3 skeleton_centerline.py $D/isa_BP3D_4.0_obj_99 $D/skcache
# open vessel network from BP3D 4.0
python3 bp3d_to_bvs.py --obj-dir $D/isa_BP3D_4.0_obj_99 \
    --parts-list $L/isa_parts_list_e.txt --element-parts $L/isa_element_parts.txt \
    --skeleton-cache $D/skcache --out $D/run/vessels.csv
# brain veins: mirror the 4.3i files, convert them with the heart origin of the main run
python3 mirror_obj.py $D/BP46390_FMA3_2_1_inference_isa_FMA50762_Dural_venous_sinus $D/brain_veins_lr
python3 bp3d_to_bvs.py --obj-dir $D/brain_veins_lr --names-from-obj-header \
    --parts-list $L/isa_parts_list_e.txt --element-parts $L/isa_element_parts.txt \
    --heart-xyz-mm 11.92482294 -118.03038287 1229.78875151 --organs none \
    --skeleton-cache $D/skcache_brain --out $M/intermediate/brain_4.3i/brain_veins.csv
# closed circulation (includes the literature diameters of the gap fills)
python3 build_circulation.py --vessels $M/intermediate/vessels.csv \
    --meta $M/intermediate/vessels_meta.csv --element-parts $L/isa_element_parts.txt \
    --extra $M/intermediate/brain_4.3i/brain_veins.csv \
            $M/intermediate/brain_4.3i/brain_veins_meta.csv \
            $M/intermediate/brain_4.3i/brain_veins_report.csv \
    --report $M/vessels_closed_report.json --out $M/vessels_closed.csv
# mesh names for the GUI
python3 make_vessel_names.py $D/run/vessels_report.csv \
    $M/intermediate/brain_4.3i/brain_veins_report.csv --out $M/bp3d_file_names.csv
```

Verified on 20.12.2026 (Linux, numpy/scipy/scikit-image/trimesh current):

- Brain veins and everything from `intermediate/` on reproduce the committed
  files byte by byte: `brain_veins*.csv`, `vessels_closed.csv`,
  `vessels_closed_meta.csv`, `bp3d_file_names.csv`. The mirrored OBJ files
  differ from the ones used in December only in one header comment line.
- The first converter run does not reproduce `intermediate/vessels.csv`
  exactly. A run on all 2234 OBJ files gives 2 more segments: the anterior
  communicating artery (FJ1655) and a diagonal branch of the left anterior
  descending coronary artery (FJ2634), both missing in the committed file.
  Without these two files the meta file is identical and one snapped node
  (artery, 3 segments) lies 0.07 cm away. The OBJ set of the December run was
  probably slightly different; the committed `intermediate/` files are the
  reference for the model.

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
