#!/usr/bin/env bash
# Runs the closed BP3D model for 60 s and checks that every particle position
# lies on its vessel. Usage: run_bp3d_check.sh <bin-dir>
set -euo pipefail
BIN=$(cd "$1" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=$(cd "$HERE/../../../bp3d_import/model" && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
"$BIN/Mehlissa" --config "$HERE/../../configs/transport_bp3d_hybrid_d3.cfg" \
    --networkFile "$MODEL/vessels_closed.csv" \
    --transitionsFile "$MODEL/vessels_closed_transitions_hybrid_d3.csv" \
    --fingerprintFile none --simulationDuration 60 --numOfParticles 100 \
    --numOfCollectors 0 > run.log 2>&1
python3 "$HERE/check_positions.py" "$MODEL/vessels_closed.csv" csvNano.csv
