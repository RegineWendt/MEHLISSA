# Reference v1: unchanged MEHLISSA 2.0 core

Created 2026-12-17 from the simulation core of `main` a98d1ec (`mehlissa2.0/src`
unchanged except for the duplicate declarations in `start-mehlissa.cc`, which kept
that entry point from compiling). Compiler: g++ (Ubuntu 24.04), Release build.

| File | Command (old 95-vessel model, files from `mehlissa2.0/data/`) |
|---|---|
| `transport_95.csv.gz` | `Mehlissa --simulationDuration 120 --numOfParticles 200 --numOfCollectors 0` |
| `cancer_95_particles.csv.gz`, `cancer_95_gateway.csv.gz` | `MehlissaCancer --simulationDuration 60` (defaults otherwise) |

Note: the random generator ignores `isDeterministic` in this version (shadowed
generators in `Randomizer.cc`/`RandomStream.cc`), so these runs always use the
default-constructed `mt19937` state.
