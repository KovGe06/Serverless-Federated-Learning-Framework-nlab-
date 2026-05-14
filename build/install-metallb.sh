#!/usr/bin/env bash
set -euo pipefail

log() { echo -e "\e[36m[$(date +%T)] [METALLB]\e[0m $*"; }

DOCKER_PREFIX=$(docker network inspect kind -f '{{range .IPAM.Config}}{{println .Subnet}}{{end}}' \
    | grep -E '^[0-9]+\.' | head -n 1 | cut -d. -f1-2)

if [ -z "$DOCKER_PREFIX" ]; then
    log "HIBA: Nem sikerült IPv4 címet kinyerni a Docker 'kind' hálózatból!"
    exit 1
fi

log "Kinyert dinamikus IPv4 prefix: ${DOCKER_PREFIX}"

install_metallb() {
    local cluster=$1
    local ip_range=$2
    
    log "[$cluster] MetalLB telepítése..."
    kubectl --context "kind-$cluster" apply -f https://raw.githubusercontent.com/metallb/metallb/v0.13.12/config/manifests/metallb-native.yaml >/dev/null

    log "[$cluster] Várakozás a MetalLB podokra..."
    kubectl --context "kind-$cluster" wait --namespace metallb-system \
                --for=condition=ready pod --selector=app=metallb --timeout=90s >/dev/null

    log "[$cluster] IP pool beállítása: $ip_range"
    cat <<EOF | kubectl --context "kind-$cluster" apply -f -
apiVersion: metallb.io/v1beta1
kind: IPAddressPool
metadata:
  name: example
  namespace: metallb-system
spec:
  addresses:
  - $ip_range
---
apiVersion: metallb.io/v1beta1
kind: L2Advertisement
metadata:
  name: empty
  namespace: metallb-system
EOF
}

install_metallb "sfl-global" "${DOCKER_PREFIX}.255.1-${DOCKER_PREFIX}.255.10"
install_metallb "sfl-local"  "${DOCKER_PREFIX}.255.11-${DOCKER_PREFIX}.255.20"
install_metallb "sfl-edge"   "${DOCKER_PREFIX}.255.21-${DOCKER_PREFIX}.255.30"

log "MetalLB telepítve és konfigurálva a dinamikus ${DOCKER_PREFIX}.x.x hálózaton!"