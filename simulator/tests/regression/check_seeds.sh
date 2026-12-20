#!/usr/bin/env bash
# Same seed -> identical output, different seed -> different output,
# non-deterministic runs differ. Usage: check_seeds.sh <bin-dir>
set -euo pipefail
BIN=$(cd "$1" && pwd)
DATA=$(cd "$(dirname "$0")/../../../models/old95" && pwd)
CFG=$(cd "$(dirname "$0")/../../configs" && pwd)/transport_old95.cfg
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
run() {
    "$BIN/Mehlissa" --config "$CFG" \
        --networkFile "$DATA/95_vasculature.csv" \
        --transitionsFile "$DATA/95_transitions_published.csv" \
        --fingerprintFile "$DATA/95_fingerprints.csv" \
        --simulationDuration 60 --numOfParticles 100 --numOfCollectors 0 \
        --simFile "$1" "${@:2}" > /dev/null 2>&1
    md5sum < "$1" | cut -d' ' -f1
}
a=$(run a.csv --seed 7); b=$(run b.csv --seed 7); c=$(run c.csv --seed 8)
d=$(run d.csv --isDeterministic 0); e=$(run e.csv --isDeterministic 0)
status=0
[ "$a" = "$b" ] && echo "same seed: identical" || { echo "FAILED: same seed differs"; status=1; }
[ "$a" != "$c" ] && echo "other seed: different" || { echo "FAILED: seeds 7 and 8 identical"; status=1; }
[ "$d" != "$e" ] && echo "non-deterministic: different" || { echo "FAILED: non-deterministic runs identical"; status=1; }
exit $status
