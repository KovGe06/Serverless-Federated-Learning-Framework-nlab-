#!/usr/bin/env bash
set -euo pipefail

echo "klaszterek törlése..."
kind delete cluster --name sfl-edge   || true
kind delete cluster --name sfl-local  || true
kind delete cluster --name sfl-global || true

echo "docker build cache ürítése..."
docker builder prune -a -f

echo "kötetek törlése..."
docker volume prune -f

echo "registry leállítása..."
docker stop kind-registry || true
docker rm   kind-registry || true

echo "kubeconfig törlése..."
rm -rf ~/.kube
mkdir -p ~/.kube

echo "sfl image-ek törlése..."
docker images | grep "localhost:5001/sfl-" | awk '{print $3}' | xargs -r docker rmi -f || true

echo "hálózatok takarítása..."
docker container prune -f
docker network rm kind || true
docker network prune -f

echo "kész."
