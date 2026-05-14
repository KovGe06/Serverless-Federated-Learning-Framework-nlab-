#!/usr/bin/env bash
set -euo pipefail

export KUBECONFIG="${HOME}/.kube/config"
source ./build/config.env

chmod +x build/install-kubernet.sh
chmod +x build/build-clusters.sh
chmod +x build/install-metallb.sh
chmod +x build/install-knative.sh
chmod +x build/install-skupper.sh
chmod +x build/deploy.sh
chmod +x build/build-images.sh

echo "Kubernetes eszközök telepítése..."
./build/install-kubernet.sh

echo "Kubernetes klaszterek létrehozása..."
./build/build-clusters.sh

echo "MetalLB telepítése..."
./build/install-metallb.sh

echo "Knative telepítése..."
./build/install-knative.sh

echo "Skupper virtuális hálózat kiépítése..."
./build/install-skupper.sh

echo "Docker image-ek építése..."
./build/build-images.sh

echo "Alkalmazások üzembe helyezése..."
./build/deploy.sh