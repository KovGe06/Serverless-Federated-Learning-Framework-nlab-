#!/usr/bin/env bash
set -euo pipefail

echo "SFL Klaszterek törlése..."
kind delete cluster --name sfl-edge || true
kind delete cluster --name sfl-local || true
kind delete cluster --name sfl-global || true

echo "SFL specifikus image-ek eltávolítása..."
# Töröljük a saját image-eidet, hogy kénytelen legyen újraépíteni
docker rmi sfl-gateway:latest || true
# Ha van más saját image-ed (training, preprocessing stb.), azokat is ideírhatod

echo "Docker Build Cache ürítése..."
docker builder prune -a -f

echo "Megmaradt kötetek (Volumes) törlése..."
docker volume prune -f


echo "Kind Registry leállítása és törlése..."

docker stop kind-registry || true
docker rm kind-registry || true

echo "Kubeconfig és korábbi tanúsítványok törlése..."
# A sudo-s futtatások miatt itt maradhatnak hibás jogosultságú fájlok
rm -rf ~/.kube
mkdir -p ~/.kube

echo "SFL specifikus local image-ek eltávolítása..."
# A localhost:5001-es image-eket is töröljük
docker images | grep "localhost:5001/sfl-" | awk '{print $3}' | xargs -r docker rmi -f || true

echo "Hálózatok és leállított konténerek takarítása..."
# Töröljük a 'kind' hálózatot is, hogy a registry IP-je frissülhessen
docker container prune -f
docker network rm kind || true
docker network prune -f


echo "Sikeres törlés!