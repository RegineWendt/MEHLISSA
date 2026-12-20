#!/usr/bin/env bash
# The built-in defaults of Mehlissa must equal configs/transport_bp3d_icrp_vk.cfg
# (same output with and without --config). Usage: check_defaults.sh <bin-dir>
set -euo pipefail
BIN=$(cd "$1" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
CFG="$HERE/../../configs/transport_bp3d_icrp_vk.cfg"
# config paths are relative to a directory one level below simulator/
WORK=$(mktemp -d "$HERE/../../run_check_XXXXXX")
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
ARGS=(--simulationDuration 20 --numOfParticles 50 --seed 3)
"$BIN/Mehlissa" "${ARGS[@]}" --simFile a.csv > a.log 2>&1
"$BIN/Mehlissa" "${ARGS[@]}" --config "$CFG" --simFile b.csv > b.log 2>&1
if cmp -s a.csv b.csv; then
    echo "defaults = transport_bp3d_icrp_vk.cfg"
else
    echo "FAILED: built-in defaults differ from transport_bp3d_icrp_vk.cfg"
    exit 1
fi
