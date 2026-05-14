#!/usr/bin/env bash
set -euo pipefail
source ./build/config.env

log() { echo -e "\e[34m[$(date +%T)] [SKUPPER]\e[0m $*"; }

log "Skupper inicializálása a clustereken..."
skupper --context kind-sfl-global init
skupper --context kind-sfl-local init
skupper --context kind-sfl-edge init --ingress none

log "Várakozás a Skupper LoadBalancer IP-kre és routerekre (30mp)..."
sleep 30

# 1. Local csatlakozik a Global-hoz
log "Hálózat összekötése: Local -> Global"
skupper --context kind-sfl-global token create /tmp/global-token.yaml
skupper --context kind-sfl-local link create /tmp/global-token.yaml

# 2. Edge csatlakozik a Local-hoz
log "Hálózat összekötése: Edge -> Local"
skupper --context kind-sfl-local token create /tmp/local-token.yaml
skupper --context kind-sfl-edge link create /tmp/local-token.yaml

# 3. Edge csatlakozik a Global-hoz
log "Hálózat összekötése (Közvetlen): Edge -> Global"
skupper --context kind-sfl-global token create /tmp/global-edge-token.yaml
skupper --context kind-sfl-edge link create /tmp/global-edge-token.yaml

log "Knative Brókerek átdobása a Skupper hálózatba (TCP Proxy segítségével)..."

# Segédfüggvény a Bróker proxy telepítéséhez és megosztásához
expose_broker() {
    local cluster=$1
    local skupper_address=$2
    
    cat <<EOF | kubectl --context "kind-$cluster" apply -f -
apiVersion: apps/v1
kind: Deployment
metadata:
  name: broker-proxy
  namespace: default
spec:
  replicas: 1
  selector:
    matchLabels:
      app: broker-proxy
  template:
    metadata:
      labels:
        app: broker-proxy
    spec:
      containers:
      - name: socat
        image: alpine/socat
        # Itt a Kourier helyett már a Knative Eventing belső brókerére mutatunk!
        args: ["tcp-listen:80,fork,reuseaddr", "tcp-connect:broker-ingress.knative-eventing.svc.cluster.local:80"]
        ports:
        - containerPort: 80
EOF
    log "[$cluster] Várakozás a broker-proxy indulására..."
    kubectl --context "kind-$cluster" wait --for=condition=available deployment/broker-proxy --timeout=60s
    
    log "[$cluster] Bróker megosztása a Skupper hálózaton '$skupper_address' néven..."
    skupper --context "kind-$cluster" expose deployment broker-proxy --address "$skupper_address" --port 80
}

expose_broker "sfl-global" "global-broker"
expose_broker "sfl-local" "local-broker"
expose_broker "sfl-edge" "edge-broker"

log "Skupper hálózat kész! A Brókerek mostantól látják egymást."