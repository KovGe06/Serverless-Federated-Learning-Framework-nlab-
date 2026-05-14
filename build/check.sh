#!/usr/bin/env bash

# Színek a jobb olvashatóságért
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${YELLOW}🔍 SFL Rendszerállapot Ellenőrzése...${NC}\n"

# 1. Podok állapotának ellenőrzése
echo -e "--- [ Podok állapota ] ---"
PODS=$(kubectl get pods --no-headers 2>/dev/null)
if [ -z "$PODS" ]; then
    echo -e "${RED}❌ Nincsenek futó podok!${NC}"
else
    echo "$PODS" | while read -r line; do
        if echo "$line" | grep -q "Running"; then
            echo -e "${GREEN}✅ $line${NC}"
        else
            echo -e "${RED}❌ $line${NC}"
        fi
    done
fi

# 2. Knative Broker ellenőrzése
echo -e "\n--- [ Knative Broker ] ---"
BROKER=$(kubectl get broker default -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)
if [ "$BROKER" == "True" ]; then
    echo -e "${GREEN}✅ Broker (default): READY${NC}"
else
    echo -e "${RED}❌ Broker (default): NOT READY vagy hiányzik${NC}"
fi

# 3. Triggerek ellenőrzése
echo -e "\n--- [ Knative Triggerek ] ---"
TRIGGERS=("trigger-preprocessing" "trigger-training" "trigger-updater")
for t in "${TRIGGERS[@]}"; do
    T_STATUS=$(kubectl get trigger "$t" -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)
    if [ "$T_STATUS" == "True" ]; then
        echo -e "${GREEN}✅ $t: READY${NC}"
    else
        echo -e "${RED}❌ $t: NOT READY${NC}"
    fi
done

# 4. Valkey (Redis) ellenőrzése
echo -e "\n--- [ Adattároló (Valkey) ] ---"
VALKEY_READY=$(kubectl get pod -l app=valkey -o jsonpath='{.items[0].status.containerStatuses[0].ready}' 2>/dev/null)
if [ "$VALKEY_READY" == "true" ]; then
    echo -e "${GREEN}✅ Valkey Pod: READY${NC}"
else
    echo -e "${RED}❌ Valkey Pod: NOT READY vagy nem található${NC}"
fi

# 5. Knative Service-ek (URL-ek)
echo -e "\n--- [ Szolgáltatás Végpontok ] ---"
kubectl get ksvc --no-headers | awk '{print $1 " -> " $2}' | while read -r line; do
    echo -e "${YELLOW}🔗 $line${NC}"
done
# 6. Csatornák (Channels) ellenőrzése
echo -e "\n--- [ Knative Csatornák ] ---"
# Megnézzük az általános csatornákat ÉS a konkrét InMemory csatornákat is
CHANNELS=$(kubectl get channels,inmemorychannels --no-headers 2>/dev/null)

if [ -z "$CHANNELS" ]; then
    echo -e "${RED}❌ Nincsenek csatornák! (A Bróker nem fog működni)${NC}"
else
    # Eltávolítjuk a duplikációkat (ha ugyanazt látná mindkét helyen)
    echo "$CHANNELS" | sort -u | while read -r line; do
        if echo "$line" | grep -q "True"; then
            echo -e "${GREEN}✅ $line${NC}"
        else
            echo -e "${YELLOW}⏳ $line (Várakozás...)${NC}"
        fi
    done
fi
echo -e "\n${YELLOW}--- Ellenőrzés vége ---${NC}"