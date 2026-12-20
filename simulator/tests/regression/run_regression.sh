#!/usr/bin/env bash
# Regression runs of the old 95-vessel body model against stored reference
# outputs. Usage: run_regression.sh <bin-dir> [reference-version] [extra compare args]
# Example: tests/regression/run_regression.sh build/../bin v1
set -euo pipefail
BIN=$(cd "$1" && pwd)
VER=${2:-v1}
shift; shift || true
HERE=$(cd "$(dirname "$0")" && pwd)
DATA=$(cd "$HERE/../../../models/old95" && pwd)
REF="$HERE/reference/$VER"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
# --legacySkip 1: the stored references were produced before the skip fix
MODEL=(--legacySkip 1 --legacyStreams 1 --networkFile "$DATA/95_vasculature.csv"
       --transitionsFile "$DATA/95_transitions_published.csv"
       --fingerprintFile "$DATA/95_fingerprints.csv")
status=0

echo "== transport scenario (200 particles, 120 s)"
# the built-in defaults of Mehlissa are the BP3D model: start from the old config
"$BIN/Mehlissa" --config "$HERE/../../configs/transport_old95.cfg" "${MODEL[@]}" --simulationDuration 120 --numOfParticles 200 \
    --numOfCollectors 0 > transport.log 2>&1
python3 "$HERE/compare_csv.py" "$REF/transport_95.csv.gz" csvNano.csv "$@" || status=1

echo "== cancer scenario (defaults, 60 s)"
"$BIN/MehlissaCancer" "${MODEL[@]}" --simulationDuration 60 > cancer.log 2>&1
python3 "$HERE/compare_csv.py" "$REF/cancer_95_particles.csv.gz" csvnano.csv "$@" || status=1
python3 "$HERE/compare_csv.py" "$REF/cancer_95_gateway.csv.gz" gwDetect.csv || status=1
exit $status
