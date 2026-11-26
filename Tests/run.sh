#!/usr/bin/env bash
# Az összes mérés sorban. A beállítások env változókkal felülírhatók, pl.:
#   ROUNDS=5 SCALE_ROUNDS=2 STRAGGLER_ROUNDS=3 CLIENTS="4 8" bash Tests/run.sh
# ROUNDS:           a pontosságot mérő futások (centralizált, legkisebb kliensszám, FL problémák)
# SCALE_ROUNDS:     a skálázódás futásai (a nagyobb kliensszámok), itt csak a körídő számít
# STRAGGLER_ROUNDS: a lassú kliens futásai, itt is csak a körídő számít
# A python-ban torch kell (pl. PY=.venv/bin/python bash Tests/run.sh).

cd "$(dirname "$0")"
PY="${PY:-python3}"
export ROUNDS="${ROUNDS:-30}"
export SCALE_ROUNDS="${SCALE_ROUNDS:-3}"
export STRAGGLER_ROUNDS="${STRAGGLER_ROUNDS:-10}"

$PY test_centralized.py  # viszonyítási alap: centralizált GRU
$PY test_fl.py            # aggregátor x kliensszám x lokális aggregátorok
$PY test_problems.py      # FL problémák x aggregátor
$PY test_efficiency.py    # hideg/meleg kör, nullára skálázás, inferencia
$PY plot.py               # ábrák és results/summary.md
