#!/usr/bin/env bash
# run.sh — SFL Benchmark orchestrátor
#
# Sorban futtatja:
#   1. Integrációs teszt     (test_integration.py)
#   2. Skálázhatóság   (test_scalability.py — N kliens × M local agg × aggregátor)
#   3. Konvergencia teszt    (test_convergence.py — modell × aggregátor mátrix)
#   4. Plot generálás        (plot_results.py)
#
# Konfiguráció (env változókkal felülírható):
#   CLIENT_SCALES   "4 8 16 32 64"
#   AGG_SCALES      "2 4 8 16"
#   ROUNDS          5
#   AGGREGATORS     "fed_avg fed_median fed_weighted_avg"
#   MODELS          "linear_regression neural_trajectory pytorch_trajectory mnist_model ResNet_model"
#   MODEL_ROUNDS    10
#   MODEL_CLIENTS   "1 2"
#   SKIP_INTEGRATION  ""   (ha be van állítva, kihagyja)
#   SKIP_SCALE        ""
#   SKIP_MODELS       ""
#   SKIP_PLOT         ""
#   STOP_ON_FAILURE   ""   (ha be van állítva, leáll az első hibánál)
#
#   bash Tests/run.sh
#   CLIENT_SCALES="64" AGG_SCALES="8" ROUNDS=5 bash Tests/run.sh
#   SKIP_INTEGRATION=1 SKIP_MODELS=1 bash Tests/run.sh

set -uo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="python3"

CLIENT_SCALES="${CLIENT_SCALES:-4 16 64 256 1024}"

AGG_SCALES="${AGG_SCALES:-2 4 8 32 128 512}"

ROUNDS="${ROUNDS:-10}"

MODELS="${MODELS:-linear_regression neural_trajectory pytorch_trajectory ResNet_model}"

AGGREGATORS="${AGGREGATORS:-fed_avg fed_median fed_weighted_avg}"

MODEL_ROUNDS="${MODEL_ROUNDS:-20}"

MODEL_CLIENTS="${MODEL_CLIENTS:-1 2 4 16 64 256}"

SKIP_INTEGRATION="${SKIP_INTEGRATION:-}"
SKIP_SCALE="${SKIP_SCALE:-}"
SKIP_MODELS="${SKIP_MODELS:-}"
SKIP_PLOT="${SKIP_PLOT:-}"
STOP_ON_FAILURE="${STOP_ON_FAILURE:-}"

PASS=0
FAIL=0
SKIP=0
FAILURES=()

section() { echo ""; echo "=== $* ==="; }

run_step() {
    local label="$1"; shift
    echo "--- $label"
    if "$@"; then
        echo "ok: $label"
        (( PASS++ )) || true
    else
        echo "FAIL: $label"
        (( FAIL++ )) || true
        FAILURES+=("$label")
        if [[ -n "$STOP_ON_FAILURE" ]]; then
            _summary; exit 1
        fi
    fi
}

_summary() {
    echo ""
    echo "pass: $PASS  fail: $FAIL  skip: $SKIP"
    for f in "${FAILURES[@]}"; do echo "  FAIL: $f"; done
}

echo "SFL Benchmark  $(date '+%Y-%m-%d %H:%M')"
echo "clients=$CLIENT_SCALES  aggs=$AGG_SCALES  rounds=$ROUNDS"
echo "models=$MODELS"
echo "aggregators=$AGGREGATORS"

section "1. integrációs teszt"
if [[ -n "$SKIP_INTEGRATION" ]]; then
    echo "kihagyva"; (( SKIP++ )) || true
else
    run_step "integrációs teszt" "$PY" "$DIR/test_integration.py"
fi

section "2. skálázhatóság"
if [[ -n "$SKIP_SCALE" ]]; then
    echo "kihagyva"; (( SKIP++ )) || true
else
    for model in $MODELS; do
        for aggregator in $AGGREGATORS; do
            for n_aggs in $AGG_SCALES; do
                for n_clients in $CLIENT_SCALES; do
                    if (( n_clients < n_aggs )); then
                        echo "skip: $n_clients kliens < $n_aggs agg"
                        (( SKIP++ )) || true
                        continue
                    fi
                    run_step "${n_clients}cl x ${n_aggs}agg [$aggregator]" \
                        "$PY" "$DIR/test_scalability.py" \
                            --clients    "$n_clients" \
                            --aggs       "$n_aggs"    \
                            --rounds     "$ROUNDS"    \
                            --model      "$model"     \
                            --aggregator "$aggregator"
                done
            done
        done
    done
fi

section "3. konvergencia"
if [[ -n "$SKIP_MODELS" ]]; then
    echo "kihagyva"; (( SKIP++ )) || true
else
    client_args=()
    for c in $MODEL_CLIENTS; do client_args+=("$c"); done

    for model in $MODELS; do
        for aggregator in $AGGREGATORS; do
            run_step "$model / $aggregator" \
                "$PY" "$DIR/test_convergence.py" \
                    --model      "$model"       \
                    --aggregator "$aggregator"  \
                    --rounds     "$MODEL_ROUNDS" \
                    --clients    "${client_args[@]}"
        done
    done
fi

section "4. plot"
if [[ -n "$SKIP_PLOT" ]]; then
    echo "kihagyva"; (( SKIP++ )) || true
else
    run_step "plot" "$PY" "$DIR/plot_results.py"
fi

_summary
[[ $FAIL -eq 0 ]]
