#!/usr/bin/env bash
set -euo pipefail
source ./build/config.env

log() { echo "[$(date +%T)] $*"; }

REG_NAME='kind-registry'
REG_PORT='5001'

# 1. Local Registry létrehozása, ha még nem fut
if [ "$(docker inspect -f '{{.State.Running}}' "${REG_NAME}" 2>/dev/null || true)" != 'true' ]; then
  log "Helyi registry létrehozása (${REG_NAME})..."
  docker run -d --restart=always -p "127.0.0.1:${REG_PORT}:5000" --name "${REG_NAME}" registry:2
fi

create_cluster() {
    local name="$1" port="$2" workers="$3"
    local worker_nodes=""
    for i in $(seq 1 "$workers"); do
        worker_nodes="${worker_nodes}- role: worker
"
    done
    if kind get clusters 2>/dev/null | grep -qx "$name"; then
        log "[$name] Már létezik — kihagyva."
    else
        log "[$name] Létrehozás (hostPort: $port, $workers worker, Registry linkelés)..."
        
        # Olyan configot generálunk, ami tud a registry-ről
        cat <<EOF | kind create cluster --name "$name" --image kindest/node:v1.29.2 --config=-
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
containerdConfigPatches:
- |-
  [plugins."io.containerd.grpc.v1.cri".registry.mirrors."localhost:5001"]
    endpoint = ["http://kind-registry:5000"]
nodes:
- role: control-plane
  extraPortMappings:
  - containerPort: 31080
    hostPort: $port
    protocol: TCP
  kubeadmConfigPatches:
  - |
    kind: InitConfiguration
    nodeRegistration:
      kubeletExtraArgs:
        fail-swap-on: "false"
${worker_nodes}
EOF
    fi

    # Registry összekötése a cluster hálózatával
    docker network connect "kind" "${REG_NAME}" 2>/dev/null || true
    
    # Documentum a clusternek, hogy hol találja a registry-t
    cat <<EOF | kubectl --context "kind-$name" apply -f -
apiVersion: v1
kind: ConfigMap
metadata:
  name: local-registry-hosting
  namespace: kube-public
data:
  localRegistryHosting.v1: |
    host: "localhost:${REG_PORT}"
    help: "https://kind.sigs.k8s.io/docs/user/local-registry/"
EOF

    log "[$name] Kubeconfig exportálása..."
    kind export kubeconfig --name "$name" --kubeconfig "${HOME}/.kube/config"
}

create_cluster "sfl-global" "$PORT_GLOBAL" "$WORKERS_GLOBAL"
create_cluster "sfl-local" "$PORT_LOCAL" "$WORKERS_LOCAL"
create_cluster "sfl-edge" "$PORT_EDGE" "$WORKERS_EDGE"

log "Clusterek sikeresen létrehozva és a registry-hez kötve!"