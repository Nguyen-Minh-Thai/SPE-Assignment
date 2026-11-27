#!/usr/bin/env bash
set -euo pipefail
RUNTIME=${1:?"node | bun | spring"}
RATE=${2:-500}
DURATION=${3:-150s}
SERVER_CPUS=${SERVER_CPUS:-0-3}
LOAD_CPUS=${LOAD_CPUS:-4-7}
cd "$(dirname "$0")"
case "$RUNTIME" in
  node) PORT=8001; CMD="node app_node.js" ;;
  bun)  PORT=8002; CMD="bun app_bun.ts" ;;
  spring)
    PORT=8004
    [ -f spring-loom/target/spring-loom.jar ] || (cd spring-loom && mvn -q -DskipTests package)
    CMD="java -jar spring-loom/target/spring-loom.jar" ;;
  *) echo "runtime không hợp lệ"; exit 1 ;;
esac
export PORT
taskset -c "$SERVER_CPUS" $CMD > /dev/null 2>&1 &
SERVER=$!
trap 'kill $SERVER $STATS 2>/dev/null || true' EXIT
for _ in $(seq 1 300); do curl -sf "localhost:$PORT/work" > /dev/null && break; sleep 0.2; done
OUT="ket_qua/${RUNTIME}_rate${RATE}_$(date +%H%M%S)"
mkdir -p ket_qua
python3 measure_scpu.py --pid "$SERVER" --url "http://localhost:$PORT/work" --n 1000 | tee "$OUT.scpu.txt"
pidstat -u -r -w -p "$SERVER" 1 > "$OUT.pidstat.txt" &
STATS=$!
taskset -c "$LOAD_CPUS" k6 run -q -e URL="http://localhost:$PORT/work" -e RATE="$RATE" -e DURATION="$DURATION" \
  --summary-export "$OUT.k6.json" load.js | tee "$OUT.k6.txt"
echo "Kết quả: $OUT.*"
