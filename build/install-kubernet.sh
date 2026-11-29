#!/usr/bin/env bash
set -euo pipefail
log() { echo "[$(date +%T)] $*"; }
if ! command -v kubectl &> /dev/null; then
    log "Kubectl (Kubernetes CLI) letöltése és telepítése..."
    curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
    chmod +x kubectl
    sudo mv kubectl /usr/local/bin/
    log "Kubectl telepítve."
else
    log "Kubectl már telepítve van, kihagyva."
fi
if ! command -v kind &> /dev/null; then
    log "Kind (Kubernetes in Docker) letöltése és telepítése..."
    curl -Lo ./kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64
    chmod +x ./kind
    sudo mv ./kind /usr/local/bin/kind
    log "Kind telepítve."
else
    log "Kind már telepítve van, kihagyva."
fi
if ! command -v skupper &> /dev/null; then
    log "Skupper CLI letöltése és telepítése..."
    curl -fL https://github.com/skupperproject/skupper/releases/download/1.5.3/skupper-cli-1.5.3-linux-amd64.tgz | tar -xzf -
    chmod +x skupper
    sudo mv skupper /usr/local/bin/
    log "Skupper telepítve."
else
    log "Skupper CLI már telepítve van."
fi

if [ ! -f /etc/sysctl.d/99-kind.conf ]; then
    log "Inotify korlátok emelése a kind miatt..."
    printf "fs.inotify.max_user_instances=512\nfs.inotify.max_user_watches=524288\n" | sudo tee /etc/sysctl.d/99-kind.conf > /dev/null
    sudo sysctl --system > /dev/null
    log "Inotify korlátok beállítva."
else
    log "Az inotify korlátok már be vannak állítva."
fi
