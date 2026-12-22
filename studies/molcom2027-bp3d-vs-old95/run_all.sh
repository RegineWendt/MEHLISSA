#!/usr/bin/env bash
# Reproduces the simulation runs of the MolCom 2027 letter (raw flow logs).
# Seeds, particle numbers and durations are those in the manifest.txt files
# under results/. The raw output is large (several GB) and is NOT part of the
# repository; give an output directory outside the repository.
#
# Usage: studies/molcom2027-bp3d-vs-old95/run_all.sh <out-dir> [part ...]
#   parts: main (2x2, 10 x 1000 x 1800 s), density (BP3D 9100 particles),
#          robustness (parameter variants), longrun (4 x 5000 x 7200 s),
#          bolus (event logs, 3 velocity laws, 5 x 1000 x 90 s)
#   default: main density robustness bolus   (longrun takes about 1 h)
# Needs a built simulator (simulator/bin/Mehlissa, see docs/).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SIM=$(cd "$HERE/../../simulator" && pwd)
OUT=$(mkdir -p "$1" && cd "$1" && pwd)
shift
PARTS=${*:-"main density robustness bolus"}
RUN="$HERE/analysis/run_comparison.sh"
# config paths are relative to a directory one level below simulator/
mkdir -p "$SIM/run"
cd "$SIM/run"
for part in $PARTS; do
    case $part in
    main)       MODELS="bp3d_icrp_vk old95_icrp old95 bp3d_hybrid_d3" \
                    "$RUN" "$SIM/bin" "$OUT/main_runs/p1000" 10 1000 1800 ;;
    density)    MODELS="bp3d_icrp_vk" \
                    "$RUN" "$SIM/bin" "$OUT/final/p9100" 10 9100 1800 ;;
    robustness) MODELS="bp3d_icrp_vk_g27 bp3d_icrp_vk_a2 bp3d_icrp_vk_d2 bp3d_monahan_vk" \
                    "$RUN" "$SIM/bin" "$OUT/final/robustness" 10 1000 1800 ;;
    longrun)    MODELS="bp3d_icrp_vk" \
                    "$RUN" "$SIM/bin" "$OUT/final/long_run" 4 5000 7200 ;;
    bolus)      IDS=$(python3 "$SIM/evaluation/bolus_arrival.py" --ids)
                for m in icrp_vu icrp_vk icrp_vd; do
                    MODELS="bp3d_$m" EXTRA="--flowLogEvents $IDS" \
                        "$RUN" "$SIM/bin" "$OUT/bolus/$m" 5 1000 90
                done ;;
    *) echo "unknown part: $part" >&2; exit 1 ;;
    esac
done
echo "raw logs in $OUT; evaluation: see results/final/README.md"
