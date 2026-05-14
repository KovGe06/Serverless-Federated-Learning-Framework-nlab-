#!/usr/bin/env bash
set -euo pipefail

export KUBECONFIG="${HOME}/.kube/config"

source ./build/config.env

LOGS_DIR="$(mktemp -d /tmp/sfl-knative-XXXXXX)"
log() { echo "[$(date +%T)] $*"; }
err() { echo "[$(date +%T)] HIBA: $*" >&2; }

install_knative() {
    local name="$1"
    local ctx="kind-$name"
    local log_file="$LOGS_DIR/$name.log"

    {
        if kubectl --context "$ctx" get ns knative-serving &>/dev/null; then
            local ready
            ready=$(kubectl --context "$ctx" -n knative-serving get deployment controller -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo "0")
            
            if [[ "$ready" -gt 0 ]]; then
                echo "[$name] Knative Serving üzemkész, telepítés kihagyva."
                return 0
            fi
            echo "[$name] Knative létezik, de nem üzemkész. Újratelepítés próbája..."
        fi

        echo "Knative Serving & Eventing telepítése: $name..."
        kubectl --context "$ctx" apply --wait=false -f "https://github.com/knative/serving/releases/download/knative-${KNATIVE_VERSION}/serving-crds.yaml"
        kubectl --context "$ctx" apply --wait=false -f "https://github.com/knative/serving/releases/download/knative-${KNATIVE_VERSION}/serving-core.yaml"
        kubectl --context "$ctx" apply --wait=false -f "https://github.com/knative/net-kourier/releases/download/knative-${KNATIVE_VERSION}/kourier.yaml"
        kubectl --context "$ctx" apply --wait=false -f "https://github.com/knative/eventing/releases/download/knative-${KNATIVE_VERSION}/eventing-crds.yaml"
        kubectl --context "$ctx" apply --wait=false -f "https://github.com/knative/eventing/releases/download/knative-${KNATIVE_VERSION}/eventing-core.yaml"
        kubectl --context "$ctx" apply --wait=false -f "https://github.com/knative/eventing/releases/download/knative-${KNATIVE_VERSION}/in-memory-channel.yaml"
        kubectl --context "$ctx" apply --wait=false -f "https://github.com/knative/eventing/releases/download/knative-${KNATIVE_VERSION}/mt-channel-broker.yaml"

        echo "Várakozás a Serving controllerekre..."
        kubectl --context "$ctx" -n knative-serving rollout status deployment/controller --timeout=150s
        kubectl --context "$ctx" -n knative-serving rollout status deployment/webhook --timeout=150s

        echo "Várakozás a webhook elérhetőségére..."
        for i in {1..30}; do
            if kubectl --context "$ctx" -n knative-serving run webhook-test \
                --image=busybox --restart=Never --rm -it \
                --command -- wget -qO- https://webhook.knative-serving.svc:443 \
                &>/dev/null; then
                break
            fi
            echo "  Webhook még nem elérhető ($i/30)..."
            sleep 5
        done


        echo "Hálózati beállítások (Kourier + sslip.io)..."
        kubectl --context "$ctx" patch configmap/config-network -n knative-serving --type merge -p '{"data":{"ingress-class":"kourier.ingress.networking.knative.dev"}}'
        kubectl --context "$ctx" patch configmap/config-domain -n knative-serving --type merge -p '{"data":{"127.0.0.1.sslip.io":""}}'
        
        echo "Várakozás a Kourier gateway-re..."
        kubectl --context "$ctx" -n kourier-system rollout status deployment/3scale-kourier-gateway --timeout=300s
        
        echo "Kourier port patch (31080)..."
        kubectl --context "$ctx" patch svc kourier -n kourier-system --type='merge' -p='{"spec":{"type":"NodePort","ports":[{"name":"http2","port":80,"targetPort":8080,"nodePort":31080,"protocol":"TCP"},{"name":"https","port":443,"targetPort":8443,"protocol":"TCP"}]}}'


        echo "Registry digest ellenőrzés kikapcsolása (lokális képekhez)..."

        kubectl --context "$ctx" patch configmap config-deployment \
            -n knative-serving \
            --type merge \
            -p '{"data":{"registries-skipping-tag-resolving":"docker.io,kind.local,localhost:5001,kind-registry:5000"}}'

        echo "Várakozás az Eventing controllerekre..."
        kubectl --context "$ctx" -n knative-eventing rollout status deployment/eventing-controller --timeout=300s
        kubectl --context "$ctx" -n knative-eventing rollout status deployment/imc-controller --timeout=300s

        echo "Alapértelmezett csatorna-típus beállítása (InMemoryChannel)..."
        kubectl --context "$ctx" apply -f ./Client/knative-setup.yaml

        echo "Kész."
    } > "$log_file" 2>&1
}

log "Logok helye: $LOGS_DIR/"

declare -A pids
for cluster in "${CLUSTERS[@]}"; do
    log "[$cluster] Telepítés indítása a háttérben..."
    install_knative "$cluster" &
    pids["$cluster"]=$!
done

failed=0
for cluster in "${CLUSTERS[@]}"; do
    if wait "${pids[$cluster]}"; then
        log "[$cluster] Knative telepítés OK"
    else
        err "[$cluster] Knative telepítés SIKERTELEN! Nézd meg a logot: $LOGS_DIR/$cluster.log"
        failed=1
    fi
done

for cluster in "${CLUSTERS[@]}"; do
    log "[$cluster] Default Broker létrehozása..."
    kubectl --context "kind-$cluster" apply -f - <<EOF
apiVersion: eventing.knative.dev/v1
kind: Broker
metadata:
  name: default
  namespace: default
EOF
done
[[ $failed -eq 0 ]] || exit 1
log "Minden clusteren Knative telepítve és üzemkész!"