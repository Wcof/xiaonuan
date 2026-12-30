#!/usr/bin/env bash
# One persona tuning round: scenarios -> samples (production settings) -> lint -> review batches.
# Usage: eval/persona/run_round.sh <round number> <persona.md>
# Needs: PERSONA_LOOP (persona-loop checkout, default ../persona-loop), PERSONA_API_KEY set in the environment.
# Output goes to .tmp/persona-work/xiaonuan/r<N>/ (not tracked by git). Reviews are done by sub-agents; then run merge_reviews.py.
set -euo pipefail

N=${1:?round number}
PERSONA=${2:?persona file}
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
LOOP=${PERSONA_LOOP:-$REPO/../persona-loop}
WORK=$REPO/.tmp/persona-work/xiaonuan
RD=$WORK/r$N
PY="python3 -I"

# Production call settings (do not change defaults without updating README/CHANGELOG)
# PERSONA_BASE_URL / PERSONA_MODEL / PERSONA_CONCURRENCY override them for non-production eval runs;
# results from overridden runs do NOT represent production SenseNova.
BASE_URL=${PERSONA_BASE_URL:-https://token.sensenova.cn/v1}
MODEL=${PERSONA_MODEL:-sensenova-6.8-flash-lite}
CONCURRENCY=${PERSONA_CONCURRENCY:-2}   # SenseNova rate limit
echo "Eval backend: $BASE_URL model=$MODEL concurrency=$CONCURRENCY"

: "${PERSONA_API_KEY:?set PERSONA_API_KEY}"
mkdir -p "$RD"
cp "$HERE/brief.md" "$WORK/brief.md"
cp "$PERSONA" "$RD/persona.md"

PREV=""
[ "$N" -gt 1 ] && [ -f "$WORK/r$((N-1))/lint.json" ] && PREV="--prev $WORK/r$((N-1))/lint.json"

$PY "$LOOP/scripts/make_scenarios.py" --custom "$HERE/custom.txt" --round "$N" \
    --lock "$WORK/scenarios.lock.json" --out "$RD/scenarios.jsonl"

$PY "$HERE/gen_prod.py" "$LOOP/scripts/gen_samples.py" \
    --persona "$RD/persona.md" --scenarios "$RD/scenarios.jsonl" --out "$RD/samples.jsonl" \
    --backend openai --base-url "$BASE_URL" --model "$MODEL" --api-key-env PERSONA_API_KEY \
    --concurrency "$CONCURRENCY"

# gen_samples records the defaults it would have sent; mark what production actually sent
$PY - "$RD/samples.jsonl.meta.json" <<'EOF'
import json, sys
p = sys.argv[1]; m = json.load(open(p))
m["temperature"] = None; m["max_tokens"] = None; m["sampling"] = "stripped by eval/persona/gen_prod.py"
json.dump(m, open(p, "w"), ensure_ascii=False, indent=1)
EOF

$PY "$LOOP/scripts/lint_samples.py" "$RD/samples.jsonl" --watch '哼:0.2,主人:0,赛博:0.2' $PREV --out "$RD/lint.json"
$PY "$LOOP/scripts/split_batches.py" "$RD/samples.jsonl" --dir "$RD/reviews" --size 40 --audit 40

echo "Round $N samples ready: $RD. Next: sub-agent reviews, then"
echo "  $PY $LOOP/scripts/merge_reviews.py $RD ${PREV:+--prev $WORK/r$((N-1))/scores.json}"
