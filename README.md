# MEHLISSA

MEHLISSA (Medical Holistic Simulation Architecture for Nanonetworks in Humans)
simulates the global movement of particles and nanodevices through the human
circulatory system. MEHLISSA 2.0 is a standalone simulator (no ns-3). It runs
the published 95-segment body model and a new anatomically detailed 3D body
model built from BodyParts3D.

## Repository layout

| Folder | Contents |
|---|---|
| `simulator/` | MEHLISSA 2.0: C++ sources (`src/`), scenario configs (`configs/`), web GUI (`gui/`), visualizer (`visualizer/`, based on BVS-Vis), general evaluation scripts (`evaluation/`), tests |
| `models/` | ready-to-use body models, input of the simulator: `old95/` (published 95-segment model) and `bp3d/` (BodyParts3D model, closed circulation) with their transition probabilities, transit times and diameters |
| `model-generation/` | how the BP3D model is built: `geometry/` (meshes to closed vessel graph) and `hemodynamics/` (flow shares, transition probabilities, transit times) |
| `studies/` | one folder per study or publication, with run scripts, analysis scripts and small result files |
| `docs/` | guides and background documents |
| `literature/` | papers on BloodVoyagerS, MEHLISSA and the visualizer |
| `legacy/` | old ns-3 version of MEHLISSA and files no longer used |

Large raw outputs (particle positions, flow logs) and the BodyParts3D OBJ
files are not stored in Git; see `docs/getting_started.md`.

## Quick start

```
cd simulator/src && cmake . && make           # needs a C++ toolchain, CMake, Boost
mkdir -p ../run && cd ../run                   # configs use paths relative to simulator/run
../bin/Mehlissa --config ../configs/transport_bp3d_icrp_vk.cfg \
    --seed 1 --numOfParticles 1000 --simulationDuration 120 --simFile sim.csv
python3 ../gui/server.py                        # optional: web GUI at http://127.0.0.1:8765/
```

Guides:
- [Getting started](docs/getting_started.md): build, run, GUI, visualizer, evaluation, tests, where results go
- [Building the BP3D model](docs/model_generation.md)
- [Simulator details and the CAR-T scenario](simulator/README.md), [Windows setup](simulator/README_Windows_setup.md)
- Study of the MolCom 2027 letter: [studies/molcom2027-bp3d-vs-old95](studies/molcom2027-bp3d-vs-old95/README.md)

## Citation

If you use MEHLISSA 2.0, please cite the references listed in
[simulator/README.md](simulator/README.md#references).

The BP3D body model is derived from BodyParts3D:
BodyParts3D, (c) The Database Center for Life Science, licensed under
CC Attribution 4.0 International. N. Mitsuhashi et al., "BodyParts3D: 3D
structure database for anatomical concepts," Nucleic Acids Research 37
(2009), D782-D785.

## License

The visualizer (`simulator/visualizer/`) is licensed under GPLv3 (see its
`LICENSE`). A license for the rest of the repository is still to be added.
