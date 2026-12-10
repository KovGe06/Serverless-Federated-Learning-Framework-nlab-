#!/usr/bin/env bash
# A két kiegészítő mérési sor, egyszer lefuttatva:
#  1. hierarchia nélkül (flat): egyetlen lokális aggregátor -> results/flat
#  2. a változó sebességű felvételeken (Tests/vary_mot.py) -> results/var
# Csak azok a mérések futnak, ahol a hierarchia vagy az adat változtathat az eredményen.
# A python-ban torch kell (pl. PY=.venv/bin/python bash Tests/run_extra.sh).

cd "$(dirname "$0")"
PY="${PY:-python3 -u}"

# 1. hierarchia nélkül
# köridő 4 és 32 klienssel (a pontosság átlaggal ugyanaz, mint hierarchiával)
FLAT=1 OUT=flat CLIENTS="4 32" LOCAL_AGGS=1 AGGREGATORS=fed_avg $PY test_fl.py
# FL problémák 6 klienssel, ugyanúgy, mint a hierarchikus mérés (ott 2 lokális aggregátor volt)
FLAT=1 OUT=flat PROBLEM_CLIENTS=6 PROBLEM_LOCAL_AGGS=1 PROBLEM_CASES="normal:fed_avg noisy_client:fed_median attacker_client:fed_median fedbary_off:fed_avg fedbary_on:fed_avg straggler_no_timeout:fed_avg straggler_timeout30:fed_avg" $PY test_problems.py

# 2. változó sebességű adaton
MOT=_var OUT=var $PY test_centralized.py
MOT=_var OUT=var $PY test_single_camera.py
MOT=_var OUT=var CLIENTS=4 LOCAL_AGGS=1 $PY test_fl.py
MOT=_var OUT=var PROBLEM_CASES="normal:fed_avg iid:fed_avg noisy_client:fed_avg noisy_client:fed_median noisy_client:fed_weighted_avg fedbary_off:fed_avg fedbary_on:fed_avg" $PY test_problems.py
