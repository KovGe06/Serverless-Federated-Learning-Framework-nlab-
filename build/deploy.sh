#!/usr/bin/env bash
set -euo pipefail
source build/config.env
cd "$(dirname "$0")/.."   

log() { echo -e "\e[34m[$(date +%T)] [DEPLOY]\e[0m $*"; }

TOTAL_CLIENTS=$((NUM_LOCAL_AGGS * NUM_CLIENTS_PER_LOCAL))
export REGISTRY="${EXTERNAL_REGISTRY}"

log "Knative konfigurálása a clusterekben..."
for cluster in sfl-global sfl-local sfl-edge; do
    kubectl --context "kind-${cluster}" patch configmap config-domain \
        -n knative-serving --type merge \
        -p '{"data":{"127.0.0.1.sslip.io":""}}'

    kubectl --context "kind-${cluster}" patch configmap config-deployment \
        -n knative-serving --type merge \
        -p "{\"data\":{\"registries-skipping-tag-resolving\":\"docker.io,kind.local,${REGISTRY},localhost:5001\"}}"
done

log "[sfl-global] Global Aggregator telepítése..."
export MODE="global"
export LOCAL_ID="global-aggregator"
export KSVC_SUFFIX="-global"
export THRESHOLD="${THRESHOLD_GLOBAL}"

# Kliens eszközök IP címei
CLIENT_URLS_VALUE=""
for i in $(seq 1 "${TOTAL_CLIENTS}"); do
    URL="http://updater-client-${i}" 
    CLIENT_URLS_VALUE="${CLIENT_URLS_VALUE:+${CLIENT_URLS_VALUE},}${URL}"
done
export CLIENT_URLS="${CLIENT_URLS_VALUE}"

envsubst '${REGISTRY} ${TAG} ${MODE} ${LOCAL_ID} ${KSVC_SUFFIX} ${THRESHOLD} ${CLIENT_URLS}' \
    < Aggregator/global_manifest.yaml \
    | kubectl --context kind-sfl-global apply -f -




log "[sfl-local] Lokális aggregátorok telepítése..."
export MODE="local"
export THRESHOLD="${THRESHOLD_LOCAL}"

for i in $(seq 1 "${NUM_LOCAL_AGGS}"); do
    export LOCAL_ID="local-agg-${i}"
    export KSVC_SUFFIX="-local-agg-${i}"
    
    envsubst '${REGISTRY} ${TAG} ${MODE} ${LOCAL_ID} ${KSVC_SUFFIX} ${THRESHOLD}' \
        < Aggregator/local_manifest.yaml \
        | kubectl --context kind-sfl-local apply -f -
done




log "[sfl-edge] Kliensek telepítése..."
for i in $(seq 1 "${TOTAL_CLIENTS}"); do
    export CLIENT_ID="client-${i}"
    export KSVC_SUFFIX="-client-${i}"
    
    envsubst '${REGISTRY} ${TAG} ${CLIENT_ID} ${KSVC_SUFFIX}' \
        < Client/manifest.yaml \
        | kubectl --context kind-sfl-edge apply -f -
done

log "Várakozás az indulásra..."
for cluster in sfl-global sfl-local sfl-edge; do
    kubectl --context "kind-${cluster}" wait --for=condition=Ready ksvc --all --timeout=120s --namespace=default || true
done
log "Deploy kész!"