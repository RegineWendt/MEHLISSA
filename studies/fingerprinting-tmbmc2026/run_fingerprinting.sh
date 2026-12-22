#!/bin/bash
# Fingerprinting runs (TMBMC 2026 scenario): 1000 nanolocators, 1000 or
# 10 000 nanocollectors, no plain particles, 10 seeds per variant.
# Writes one event log per run to $OUT (default: simulator/run/fingerprinting).
# Usage: run_fingerprinting.sh [jobs]   (needs simulator/bin/Mehlissa)
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SIM=$HERE/../../simulator
OUT=${OUT:-$SIM/run/fingerprinting}
JOBS=${1:-4}
mkdir -p "$SIM/run" "$OUT"

run() {  # variant collectors seed
    V=$1; C=$2; S=$3
    M=../../models
    PUB="--transitionsFile $M/old95/95_transitions_published.csv"
    OLD="--config ../configs/transport_old95.cfg --injectionVessel 64 --fingerprintReadout 33"
    TIS="--fingerprintFile $M/old95/95_fingerprints_tissues.csv"
    BP="--config ../configs/transport_bp3d_icrp_vk.cfg --injectionVessel 1370 --fingerprintReadout $(cat "$SIM/../models/bp3d/bp3d_readout_wrist_left.txt")"
    L="--legacyFingerprintCheck 1"
    case $V in
      P)   X="$OLD $PUB --legacyStreams 1 --legacySkip 0 $L";;   # ns-3 behaviour (paper)
      S)   X="$OLD $PUB --legacyStreams 1 --legacySkip 1 $L";;   # + skip bug of early 2.0
      P9)  X="$OLD --legacyStreams 1 --legacySkip 0 $L";;        # + vessel-9 fix
      PSt) X="$OLD $PUB --legacyStreams 0 --legacySkip 0 $L";;   # + random stream after Kind-2
      N)   X="$OLD $L";;                                         # all fixes up to 18.12.2026
      NF)  X="$OLD";;                                            # + pass-through check
      NFT) X="$OLD $TIS";;                                       # + tissues of Table IV
      OIT) X="${OLD/transport_old95.cfg/transport_old95_icrp.cfg} $TIS";;  # old model, ICRP 89
      B)   X="$BP --fingerprintFile $M/bp3d/bp3d_fingerprints.csv";;
      BC)  X="$BP --fingerprintFile $M/bp3d/bp3d_fingerprints_heartchambers.csv";;
    esac
    D=10800; [ "$C" -le 1000 ] && D=18000
    F=$OUT/${V}_c${C}_s${S}.csv
    [ -s "$F" ] && return 0
    (cd "$SIM/run" && ../bin/Mehlissa $X --simulationDuration $D --numOfParticles 0 \
        --numOfCollectors $C --numOfLocators 1000 --seed $S --simFile "" --gwFile "" \
        --fingerprintLog "$F.tmp" > /dev/null) && mv "$F.tmp" "$F"
}
export -f run; export SIM OUT
for C in 1000 10000; do for V in P S P9 PSt N NF NFT OIT B BC; do
  for S in 5489 1 2 3 4 5 6 7 8 9; do echo "$V $C $S"; done; done; done |
  xargs -P "$JOBS" -L1 bash -c 'run $0 $1 $2'
echo "done: $OUT"
