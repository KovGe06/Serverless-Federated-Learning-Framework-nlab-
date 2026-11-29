import os

from common import setup, run_round, load_test, evaluate_global, save

ROUNDS = int(os.getenv("ROUNDS", "30"))
SCALE_ROUNDS = int(os.getenv("SCALE_ROUNDS", "3"))
AGGREGATORS = os.getenv("AGGREGATORS", "fed_avg fed_median fed_weighted_avg").split()
CLIENTS = [int(x) for x in os.getenv("CLIENTS", "4 8 16 32 64 128 256 512").split()]
LOCAL_AGGS = [int(x) for x in os.getenv("LOCAL_AGGS", "1 2 4").split()]

test_data = load_test()

for aggregator in AGGREGATORS:
    for clients in CLIENTS:
        for local_aggs in LOCAL_AGGS:
            print(f"\n=== {aggregator}, {clients} kliens, {local_aggs} lokális aggregátor ===")
            setup(aggregator, clients, local_aggs)

            if clients == CLIENTS[0]:
                rounds = ROUNDS
            else:
                rounds = SCALE_ROUNDS

            history = []
            for r in range(1, rounds + 1):
                seconds = run_round(clients, local_aggs)
                if seconds is None:
                    print(f"  {r}. kör: nem lett kész!")
                    break
                result = evaluate_global(test_data)
                result["round"] = r
                result["time"] = seconds
                history.append(result)
                print(f"  {r}. kör: {seconds:.1f} s  ADE={result['ade']:.2f}  FDE={result['fde']:.2f}  "
                      f"torzítás=({result['bias_x']:+.2f}, {result['bias_y']:+.2f})")

            save(f"fl_{aggregator}_{clients}cl_{local_aggs}agg.json", {
                "aggregator": aggregator, "clients": clients, "local_aggs": local_aggs,
                "history": history,
            })
