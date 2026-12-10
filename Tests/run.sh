#!/usr/bin/env bash
# Az összes mérés, REPEATS-szer (alapból 5-ször) egymás után.
# Minden ismétlés a results/run_<N> mappába ment, a plot.py ezekből számol átlagot és szórást.
# A beállítások env változókkal felülírhatók, pl.:
#   REPEATS=2 ROUNDS=5 SCALE_ROUNDS=2 STRAGGLER_ROUNDS=3 CLIENTS="4 8" bash Tests/run.sh
# A python-ban torch kell (pl. PY=.venv/bin/python bash Tests/run.sh).

cd "$(dirname "$0")"
PY="${PY:-python3}"
export ROUNDS="${ROUNDS:-30}"
export SCALE_ROUNDS="${SCALE_ROUNDS:-3}"
export STRAGGLER_ROUNDS="${STRAGGLER_ROUNDS:-10}"
REPEATS="${REPEATS:-5}"

$PY test_centralized.py  # viszonyítási alap: centralizált GRU (rögzített maggal, ezért elég egyszer)
$PY test_single_camera.py  # centralizált GRU egyetlen felvételen, minden felvételre külön (szintén elég egyszer)

for RUN in $(seq 1 "$REPEATS"); do
    export RUN
    $PY test_fl.py            # aggregátor x kliensszám x lokális aggregátorok
    $PY test_problems.py      # FL problémák x aggregátor
    $PY test_dp.py            # differenciális adatvédelem 4 és 32 klienssel
    $PY test_efficiency.py    # hideg/meleg kör, nullára skálázás, inferencia
done

unset RUN
$PY plot.py               # ábrák és results/summary.md
