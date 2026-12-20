#!/usr/bin/env bash
# Transport runs of the old and the BP3D model with identical
# parameters and seeds. Usage (from simulator/run or any directory one
# level below simulator/):
#   ../../studies/molcom2027-bp3d-vs-old95/analysis/run_comparison.sh <bin-dir> <out-dir> [seeds] [particles] [duration]
set -euo pipefail
BIN=$(cd "$1" && pwd)
OUT=$2
SEEDS=${3:-10}
PARTICLES=${4:-1000}
DURATION=${5:-1800}
CFG=$(cd "$(dirname "$0")/../../../simulator/configs" && pwd)
mkdir -p "$OUT"
# MODELS and EXTRA (further Mehlissa options, e.g. "--legacySkip 1") can be
# set in the environment.
EXTRA=${EXTRA:-}
MODELS=${MODELS:-"old95 bp3d_hybrid_d3 bp3d_hybrid_d2"}
{
    echo "date: $(date -u +%FT%TZ)"
    echo "commit: $(git -C "$CFG" rev-parse HEAD)"
    echo "seeds: 1..$SEEDS, particles: $PARTICLES, duration: $DURATION s"
    echo "models: $MODELS"
    echo "extra options: $EXTRA"
} > "$OUT/manifest.txt"
jobs=()
for m in $MODELS; do
    for s in $(seq 1 "$SEEDS"); do
        jobs+=("$m $s")
    done
done
printf '%s\n' "${jobs[@]}" | xargs -P "$(nproc)" -L 1 bash -c '
    m=$0; s=$1
    start=$(date +%s.%N)
    cfg="'"$CFG"'/transport_$m.cfg"
    [ -f "$cfg" ] || cfg="'"$CFG"'/variants/transport_$m.cfg"
    "'"$BIN"'/Mehlissa" --config "$cfg" --seed "$s" \
        --numOfParticles '"$PARTICLES"' --simulationDuration '"$DURATION"' \
        --simFile none --gwFile /dev/null --flowLog "'"$OUT"'/${m}_s$s" '"$EXTRA"' \
        > "'"$OUT"'/${m}_s$s.log" 2>&1
    end=$(date +%s.%N)
    echo "$m,$s,$(echo "$end - $start" | bc)" >> "'"$OUT"'/runtime.csv"
'
echo "done: $OUT"
