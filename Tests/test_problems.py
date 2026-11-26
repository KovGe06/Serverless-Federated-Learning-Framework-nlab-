import os
import time

import requests

from common import EDGE, LOCAL, GATEWAY, GATEWAY_HOST, setup, run_round, set_env, load_test, evaluate_global, save

ROUNDS = int(os.getenv("ROUNDS", "30"))
STRAGGLER_ROUNDS = int(os.getenv("STRAGGLER_ROUNDS", "10"))
AGGREGATORS = os.getenv("AGGREGATORS", "fed_avg fed_median fed_weighted_avg").split()
CLIENTS = 6
LOCAL_AGGS = 2

# név: (client-1 kérésének plusz mezői, minden kliens kérésének plusz mezői, átállított env változók)
PROBLEMS = {
    "normal":               ({}, {}, []),
    "iid":                  ({}, {"split": "iid"}, []),
    "noisy_client":         ({"noise": 1.0}, {}, []),
    "attacker_client":      ({"attack": 10}, {}, []),
    "fedbary_off":          ({"noise": 0.3}, {}, []),
    "fedbary_on":           ({"noise": 0.3}, {}, [(EDGE, "preprocessing", "FEDBARY_DATA_FILTERING_ENABLED", 1)]),
    "dp_eps100":            ({}, {}, [(EDGE, "training", "DIFFERENTIAL_PRIVACY_EPSILON", 100)]),
    "dp_eps10":             ({}, {}, [(EDGE, "training", "DIFFERENTIAL_PRIVACY_EPSILON", 10)]),
    "straggler_no_timeout": ({"delay": 60}, {}, [(LOCAL, "counter-local", "AGGREGATION_TIMEOUT_S", 0)]),
    "straggler_timeout30":  ({"delay": 60}, {}, [(LOCAL, "counter-local", "AGGREGATION_TIMEOUT_S", 30)]),
}

# a manifestekben lévő alapértékek, ezekre állítjuk vissza
DEFAULTS = {"FEDBARY_DATA_FILTERING_ENABLED": 0, "DIFFERENTIAL_PRIVACY_EPSILON": 0, "AGGREGATION_TIMEOUT_S": 180}

test_data = load_test()

for problem, (bad_client, everyone, envs) in PROBLEMS.items():
    for aggregator in AGGREGATORS:
        print(f"\n=== {problem}, {aggregator} ===")
        for context, service, name, value in envs:
            set_env(context, service, name, value)
        setup(aggregator, CLIENTS, LOCAL_AGGS)

        extra = {}
        for c in range(1, CLIENTS + 1):
            extra[c] = dict(everyone)
        extra[1].update(bad_client)

        if problem.startswith("straggler"):
            rounds = STRAGGLER_ROUNDS
        else:
            rounds = ROUNDS

        history = []
        for r in range(1, rounds + 1):
            seconds = run_round(CLIENTS, LOCAL_AGGS, extra)
            if seconds is None:
                print(f"  {r}. kör: nem lett kész!")
                break
            result = evaluate_global(test_data)
            result["round"] = r
            result["time"] = seconds
            history.append(result)
            print(f"  {r}. kör: {seconds:.1f} s  ADE={result['ade']:.2f}  FDE={result['fde']:.2f}")

        # FedBary: hány zajos adatot szűrt ki a client-1-nél
        fedbary = requests.get(f"{GATEWAY}/metrics/client-1", headers=GATEWAY_HOST).json().get("fedbary")
        if fedbary:
            print(f"  FedBary: kiszűrve {fedbary['n_removed']}, ebből zajos {fedbary['noisy_removed']}/{fedbary['n_noisy']}")

        save(f"problems_{problem}_{aggregator}.json", {
            "problem": problem, "aggregator": aggregator, "clients": CLIENTS, "local_aggs": LOCAL_AGGS,
            "history": history, "fedbary": fedbary,
        })

        for context, service, name, value in envs:
            set_env(context, service, name, DEFAULTS[name])
        time.sleep(5)
