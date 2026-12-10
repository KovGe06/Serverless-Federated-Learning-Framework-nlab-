import os

from common import EDGE, setup, run_round, set_env, load_test, evaluate_global, save, round_pods

# A differenciális adatvédelem hatása több kliensszám mellett.
# Az epsilon = 0 a védelem nélküli futás, ehhez hasonlítjuk a többit.
ROUNDS = int(os.getenv("DP_ROUNDS", os.getenv("ROUNDS", "30")))
CLIENTS = [int(x) for x in os.getenv("DP_CLIENTS", "4 32").split()]
EPSILONS = [int(x) for x in os.getenv("DP_EPSILONS", "0 1000 100 10").split()]
AGGREGATOR = os.getenv("DP_AGGREGATOR", "fed_avg")
LOCAL_AGGS = int(os.getenv("DP_LOCAL_AGGS", "2"))

test_data = load_test()

for clients in CLIENTS:
    for epsilon in EPSILONS:
        print(f"\n=== DP, {clients} kliens, epsilon = {epsilon} ===")
        set_env(EDGE, "training", "DIFFERENTIAL_PRIVACY_EPSILON", epsilon)
        setup(AGGREGATOR, clients, LOCAL_AGGS)

        history = []
        for r in range(1, ROUNDS + 1):
            seconds = run_round(clients, LOCAL_AGGS)
            if seconds is None:
                print(f"  {r}. kör: nem lett kész!")
                break
            result = evaluate_global(test_data)
            result["round"] = r
            result["time"] = seconds
            result["pods"] = dict(round_pods)
            history.append(result)
            print(f"  {r}. kör: {seconds:.1f} s  ADE={result['ade']:.2f}  FDE={result['fde']:.2f}")

        save(f"dp_{clients}cl_eps{epsilon}.json", {
            "aggregator": AGGREGATOR, "clients": clients, "local_aggs": LOCAL_AGGS,
            "epsilon": epsilon, "history": history,
        })

# vissza az alapértékre, vagyis kikapcsolt védelemre
set_env(EDGE, "training", "DIFFERENTIAL_PRIVACY_EPSILON", 0)
