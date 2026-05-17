#!/usr/bin/env bash
# check.sh — SFL rendszerállapot ellenőrzése mindhárom klaszteren

CONTEXT_EDGE="${CONTEXT_EDGE:-kind-sfl-edge}"
CONTEXT_LOCAL="${CONTEXT_LOCAL:-kind-sfl-local}"
CONTEXT_GLOBAL="${CONTEXT_GLOBAL:-kind-sfl-global}"

ok=0; fail=0

check() {
    local ctx="$1" label="$2" status="$3"
    if [[ "$status" == "True" ]]; then
        echo "  ok   [$ctx] $label"
        (( ok++ )) || true
    else
        echo "  FAIL [$ctx] $label"
        (( fail++ )) || true
    fi
}

check_trigger() {
    local ctx="$1" name="$2"
    local s
    s=$(kubectl --context="$ctx" get trigger "$name" \
        -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)
    check "$ctx" "trigger/$name" "$s"
}

check_ksvc() {
    local ctx="$1" name="$2"
    local s
    s=$(kubectl --context="$ctx" get ksvc "$name" \
        -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)
    check "$ctx" "ksvc/$name" "$s"
}

check_broker() {
    local ctx="$1"
    local s
    s=$(kubectl --context="$ctx" get broker default \
        -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)
    check "$ctx" "broker/default" "$s"
}

check_valkey() {
    local ctx="$1"
    local s
    s=$(kubectl --context="$ctx" get pod -l app=valkey \
        -o jsonpath='{.items[0].status.containerStatuses[0].ready}' 2>/dev/null)
    [[ "$s" == "true" ]] && s="True"
    check "$ctx" "valkey" "$s"
}

echo "=== edge ($CONTEXT_EDGE) ==="
check_broker   "$CONTEXT_EDGE"
check_valkey   "$CONTEXT_EDGE"
check_ksvc     "$CONTEXT_EDGE" gateway
check_ksvc     "$CONTEXT_EDGE" preprocessing
check_ksvc     "$CONTEXT_EDGE" training
check_ksvc     "$CONTEXT_EDGE" updater-client
check_trigger  "$CONTEXT_EDGE" trigger-preprocessing
check_trigger  "$CONTEXT_EDGE" trigger-training
check_trigger  "$CONTEXT_EDGE" trigger-updater-client
check_trigger  "$CONTEXT_EDGE" bridge-to-local

echo ""
echo "=== local ($CONTEXT_LOCAL) ==="
check_broker   "$CONTEXT_LOCAL"
check_valkey   "$CONTEXT_LOCAL"
check_ksvc     "$CONTEXT_LOCAL" receiver-local
check_ksvc     "$CONTEXT_LOCAL" counter-local
check_ksvc     "$CONTEXT_LOCAL" aggregator-local
check_trigger  "$CONTEXT_LOCAL" trigger-receiver-local
check_trigger  "$CONTEXT_LOCAL" trigger-counter-local
check_trigger  "$CONTEXT_LOCAL" trigger-aggregator-local
check_trigger  "$CONTEXT_LOCAL" bridge-to-global

echo ""
echo "=== global ($CONTEXT_GLOBAL) ==="
check_broker   "$CONTEXT_GLOBAL"
check_valkey   "$CONTEXT_GLOBAL"
check_ksvc     "$CONTEXT_GLOBAL" receiver-global
check_ksvc     "$CONTEXT_GLOBAL" counter-global
check_ksvc     "$CONTEXT_GLOBAL" aggregator-global
check_ksvc     "$CONTEXT_GLOBAL" updater-global
check_trigger  "$CONTEXT_GLOBAL" trigger-receiver-global
check_trigger  "$CONTEXT_GLOBAL" trigger-counter-global
check_trigger  "$CONTEXT_GLOBAL" trigger-aggregator-global
check_trigger  "$CONTEXT_GLOBAL" trigger-updater-global
check_trigger  "$CONTEXT_GLOBAL" bridge-to-edge

echo ""
echo "ok: $ok  fail: $fail"
[[ $fail -eq 0 ]]
