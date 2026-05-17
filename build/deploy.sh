#!/usr/bin/env bash
set -euo pipefail
source build/config.env
cd "$(dirname "$0")/.."

log() { echo -e "\e[34m[$(date +%T)] [DEPLOY]\e[0m $*"; }

export REGISTRY="${EXTERNAL_REGISTRY}"

# Knative domain konfiguráció
log "Knative konfigurálása..."
for cluster in sfl-global sfl-local sfl-edge; do
    kubectl --context "kind-${cluster}" patch configmap config-domain \
        -n knative-serving --type merge \
        -p '{"data":{"127.0.0.1.sslip.io":""}}'

    kubectl --context "kind-${cluster}" patch configmap config-deployment \
        -n knative-serving --type merge \
        -p "{\"data\":{\"registries-skipping-tag-resolving\":\"docker.io,kind.local,${REGISTRY},localhost:5001\"}}"
done

# sfl-global
log "[sfl-global] Global Aggregator telepítése..."

export MODE="global"
export LOCAL_ID="global-aggregator"
export KSVC_SUFFIX="-global"
export THRESHOLD="${THRESHOLD_GLOBAL}"

envsubst '${REGISTRY} ${TAG} ${MODE} ${LOCAL_ID} ${KSVC_SUFFIX} ${THRESHOLD}' \
    < Aggregator/global_manifest.yaml \
    | kubectl --context kind-sfl-global apply --server-side --force-conflicts -f -

# sfl-local
log "[sfl-local] Shared Local Aggregator telepítése..."

export THRESHOLD="${THRESHOLD_LOCAL}"

envsubst '${REGISTRY} ${TAG} ${THRESHOLD}' \
    < Aggregator/local_manifest.yaml \
    | kubectl --context kind-sfl-local apply --server-side --force-conflicts -f -

# sfl-edge 
log "[sfl-edge] Client Services telepítése..."

export MODEL_NAME="${MODEL_NAME}"
export NUM_LOCAL_AGGS="${NUM_LOCAL_AGGS_ENV}"

envsubst '${REGISTRY} ${TAG} ${MODEL_NAME} ${NUM_LOCAL_AGGS}' \
    < Client/manifest.yaml \
    | kubectl --context kind-sfl-edge apply --server-side --force-conflicts -f -



# Várakozás
log "Várakozás a service-ek indulására..."
for cluster in sfl-global sfl-local sfl-edge; do
    kubectl --context "kind-${cluster}" wait --for=condition=Ready ksvc --all \
        --timeout=180s --namespace=default || true
done

log "Deploy kész!"
log "  Edge services: gateway, preprocessing, training, updater-client"
log "  Local services: receiver-local, counter-local, aggregator-local"
log "  Global threshold: ${THRESHOLD_GLOBAL} local agg  |  Local threshold: ${THRESHOLD_LOCAL} kliens/agg"
