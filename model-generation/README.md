# Model generation: BodyParts3D -> MEHLISSA body model

- `geometry/`: BodyParts3D (BP3D) vessel meshes -> vessel CSV -> closed circulation graph
- `hemodynamics/`: flow shares, transition probabilities, transit times, diameters
- `tests/`: `python3 -m pytest tests`

The order of all steps and the commands that reproduce the committed model
files: [docs/model_generation.md](../docs/model_generation.md). Output goes
to `models/bp3d/` (and `models/old95/` for the old model). This page
describes the converter `geometry/bp3d_to_bvs.py`.

Output columns: ID, Kind, x_start, y_start, z_start, x_end, y_end, z_end (cm).
Kind: 0 = artery, 1 = vein (assumption, adjust KIND in the script).
Origin: center of the heart. Coordinates in cm.

## Usage

1. Download from https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html:
   isa_BP3D_4.0_obj_99.zip (the name lists isa_parts_list_e.txt and
   isa_element_parts.txt are already in data/)
2. pip install -r requirements.txt
3. python geometry/bp3d_to_bvs.py --obj-dir isa_BP3D_4.0_obj_99 --parts-list data/isa_parts_list_e.txt --element-parts data/isa_element_parts.txt --out vessels.csv

Centre lines: by default each mesh is voxelised (0.5 mm) and thinned to a
skeleton (`skeleton_centerline.py`, needs scipy + scikit-image); every branch
becomes its own polyline with its own diameter (`_meta.csv`). Skeletons take
seconds per mesh; precompute them in parallel with
`python geometry/skeleton_centerline.py OBJ_DIR CACHE [N]` and pass `--skeleton-cache CACHE`.
`--centerline pca` gives the older slice-centroid lines (zigzag on branched or
curved meshes).

End points closer than `--snap-cm` (0.8 cm) are merged per vessel group. With
`--snap-mode ends` (default) only free vessel ends join other vessels, so
vessels that merely cross or run side by side (e.g. testicular artery over the
external iliac artery) are not fused. `--snap-mode all` is the old behaviour.

The closed circulation (directed graph, capillary transitions as Kind 2) is
built by `geometry/build_circulation.py` -> `models/bp3d/vessels_closed.csv` (+ `_meta.csv`).
Set meshes ("set of anterior intercostal veins", ...) are used by default
(`--set-meshes keep`), because the skeleton splits them into single tubes; use
`--set-meshes drop` together with `--centerline pca`.

Generated files are in `models/bp3d/`. Raw BP3D data is not part of this repository.

## Known limitations

- `models/bp3d/intermediate/vessels.csv` alone is not closed; use `models/bp3d/vessels_closed.csv`.
- Dural sinuses/cerebral veins come from the Anatomography 4.3i download
  (right side + midline); the left side is mirrored (`geometry/mirror_obj.py`).
- Single male reference body (BP3D).

## Attribution

BodyParts3D, (c) The Database Center for Life Science. Licensed under CC Attribution 4.0
International (older releases: CC BY-SA 2.1 Japan). Check the current terms at
https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html
