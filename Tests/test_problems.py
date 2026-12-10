import os
import time

import requests

from common import EDGE, LOCAL, GATEWAY, GATEWAY_HOST, setup, run_round, set_env, load_test, evaluate_global, save, round_pods

# 20 kör elég, mert a pontosság kb. 15-20 kör után már alig változik
ROUNDS = int(os.getenv("PROBLEM_ROUNDS", "20"))
STRAGGLER_ROUNDS = int(os.getenv("STRAGGLER_ROUNDS", "10"))
AGGREGATORS = os.getenv("AGGREGATORS", "fed_avg fed_median fed_weighted_avg").split()
CLIENTS = [int(x) for x in os.getenv("PROBLEM_CLIENTS", "6").split()]
LOCAL_AGGS = int(os.getenv("PROBLEM_LOCAL_AGGS", "2"))

# név: (client-1 kérésének plusz mezői, minden kliens kérésének plusz mezői, átállított env változók)
PROBLEMS = {
    "normal":               ({}, {}, []),
    "iid":                  ({}, {"split": "iid"}, []),
    "noisy_client":         ({"noise": 1.0}, {}, []),
    "attacker_client":      ({"attack": 10}, {}, []),
    "fedbary_off":          ({"noise": 0.3}, {}, []),
    "fedbary_on":           ({"noise": 0.3}, {}, [(EDGE, "preprocessing", "FEDBARY_DATA_FILTERING_ENABLED", 1)]),
    "straggler_no_timeout": ({"delay": 60}, {}, [(LOCAL, "counter-local", "AGGREGATION_TIMEOUT_S", 0)]),
    "straggler_timeout30":  ({"delay": 60}, {}, [(LOCAL, "counter-local", "AGGREGATION_TIMEOUT_S", 30)]),
}

# a manifestekben lévő alapértékek, ezekre állítjuk vissza
DEFAULTS = {"FEDBARY_DATA_FILTERING_ENABLED": 0, "DIFFERENTIAL_PRIVACY_EPSILON": 0, "AGGREGATION_TIMEOUT_S": 180}

# PROBLEM_CASES: csak a megadott eset:aggregátor párok futnak, pl. "normal:fed_avg attacker_client:fed_median"
CASES = []
if os.getenv("PROBLEM_CASES"):
    for pair in os.getenv("PROBLEM_CASES").split():
        problem, aggregator = pair.split(":")
        CASES.append((problem, aggregator))
else:
    for problem in PROBLEMS:
        for aggregator in AGGREGATORS:
            CASES.append((problem, aggregator))

test_data = load_test()

for clients in CLIENTS:
    for problem, aggregator in CASES:
        bad_client, everyone, envs = PROBLEMS[problem]
        print(f"\n=== {problem}, {aggregator}, {clients} kliens ===")
        for context, service, name, value in envs:
            set_env(context, service, name, value)
        setup(aggregator, clients, LOCAL_AGGS)

        extra = {}
        for c in range(1, clients + 1):
            extra[c] = dict(everyone)
        extra[1].update(bad_client)

        if problem.startswith("straggler"):
            rounds = STRAGGLER_ROUNDS
        else:
            rounds = ROUNDS

        history = []
        for r in range(1, rounds + 1):
            seconds = run_round(clients, LOCAL_AGGS, extra)
            if seconds is None:
                print(f"  {r}. kör: nem lett kész!")
                break
            result = evaluate_global(test_data)
            result["round"] = r
            result["time"] = seconds
            result["pods"] = dict(round_pods)
            history.append(result)
            print(f"  {r}. kör: {seconds:.1f} s  ADE={result['ade']:.2f}  FDE={result['fde']:.2f}")

        # FedBary: hány zajos adatot szűrt ki a client-1-nél
        fedbary = requests.get(f"{GATEWAY}/metrics/client-1", headers=GATEWAY_HOST).json().get("fedbary")
        if fedbary:
            print(f"  FedBary: kiszűrve {fedbary['n_removed']}, ebből zajos {fedbary['noisy_removed']}/{fedbary['n_noisy']}")

        save(f"problems_{problem}_{aggregator}_{clients}cl.json", {
            "problem": problem, "aggregator": aggregator, "clients": clients, "local_aggs": LOCAL_AGGS,
            "history": history, "fedbary": fedbary,
        })

        for context, service, name, value in envs:
            set_env(context, service, name, DEFAULTS[name])
        time.sleep(5)
