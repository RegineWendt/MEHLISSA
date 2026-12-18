#!/usr/bin/env bash
# Runs the closed BP3D model for 60 s and checks that every particle position
# lies on its vessel. Usage: run_bp3d_check.sh <bin-dir>
# The run uses simulator/run as working directory, because the paths in the
# configs are relative to a directory one level below simulator/.
set -euo pipefail
BIN=$(cd "$1" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=$(cd "$HERE/../../../models/bp3d" && pwd)
RUN="$HERE/../../run"
mkdir -p "$RUN"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$RUN"
"$BIN/Mehlissa" --config "$HERE/../../configs/transport_bp3d_icrp_vk.cfg" \
    --simulationDuration 60 --numOfParticles 100 --numOfCollectors 0 \
    --simFile "$WORK/csvNano.csv" --gwFile /dev/null > "$WORK/run.log" 2>&1
python3 "$HERE/check_positions.py" "$MODEL/vessels_closed.csv" "$WORK/csvNano.csv" \
    --diameters "$MODEL/vessels_closed_diameters.csv"
