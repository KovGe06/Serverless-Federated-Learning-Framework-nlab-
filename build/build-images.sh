#!/usr/bin/env bash
set -euo pipefail
source ./build/config.env

cd "$(dirname "$0")/.."

log() { echo -e "\e[34m[$(date +%T)] [BUILD_IMAGES]\e[0m $*"; }

build_and_tag() {
    local dockerfile_path=$1
    local image_name=$2
    local full_image="localhost:5001/${image_name}:${TAG}"
    
    if [[ -f "$dockerfile_path" ]]; then
        log "Image építése és feltöltése: $full_image..."

        local prefix="\x1b[34m[$(date +%T)] [BUILD_IMAGES]\x1b[0m"
        
        docker build -t "$full_image" -f "$dockerfile_path" . 2>&1 | sed "s/^/${prefix} /"
        docker push "$full_image" 2>&1 | sed "s/^/${prefix} /"
    fi
}

log "Docker image-ek generálása indítva..."

# Az Aggregator komponensek
build_and_tag "Aggregator/Aggregator/Dockerfile" "sfl-aggregator-aggregator"
build_and_tag "Aggregator/Counter/Dockerfile"    "sfl-aggregator-counter"
build_and_tag "Aggregator/Reciever/Dockerfile"   "sfl-aggregator-receiver"
build_and_tag "Aggregator/Updater/Dockerfile"    "sfl-aggregator-updater"
build_and_tag "Aggregator/Barycenter/Dockerfile" "sfl-aggregator-barycenter"

# A Client komponensek
build_and_tag "Client/Ingress_Gateway/Dockerfile" "sfl-client-gateway"
build_and_tag "Client/Preprocessing/Dockerfile"   "sfl-client-preprocessing"
build_and_tag "Client/Training/Dockerfile"        "sfl-client-training"
build_and_tag "Client/Updater/Dockerfile"         "sfl-client-updater"
build_and_tag "Client/FedBary/Dockerfile"         "sfl-client-fedbary"

log "Minden image kész!"