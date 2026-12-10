import os

from common import setup, run_round, load_test, evaluate_global, save, round_pods

ROUNDS = int(os.getenv("ROUNDS", "30"))
SCALE_ROUNDS = int(os.getenv("SCALE_ROUNDS", "3"))
AGGREGATORS = os.getenv("AGGREGATORS", "fed_avg fed_median fed_weighted_avg").split()
CLIENTS = [int(x) for x in os.getenv("CLIENTS", "4 16 32 64 128").split()]
LOCAL_AGGS = [int(x) for x in os.getenv("LOCAL_AGGS", "1 2 4").split()]
# ha egy kör átlagosan ennél tovább tart (vagy nem lesz kész), a nagyobb kliensszámokat kihagyjuk,
# mert ott már a gép erőforrásai a korlát, nem a keretrendszer
TOO_SLOW_S = int(os.getenv("TOO_SLOW_S", "300"))

test_data = load_test()
max_clients = CLIENTS[-1]   # e fölötti kliensszámokat már nem mérjük

for aggregator in AGGREGATORS:
    for clients in CLIENTS:
        if clients > max_clients:
            print(f"\n=== {aggregator}, {clients} kliens: kihagyva, {max_clients} kliensnél már túl lassú volt ===")
            continue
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
                result["pods"] = dict(round_pods)
                history.append(result)
                print(f"  {r}. kör: {seconds:.1f} s  ADE={result['ade']:.2f}  FDE={result['fde']:.2f}  "
                      f"torzítás=({result['bias_x']:+.2f}, {result['bias_y']:+.2f})")
                if seconds > TOO_SLOW_S:
                    print("  túl lassú, a többi kör kimarad")
                    break

            if len(history) < rounds or sum(h["time"] for h in history) / len(history) > TOO_SLOW_S:
                max_clients = min(max_clients, clients)

            save(f"fl_{aggregator}_{clients}cl_{local_aggs}agg.json", {
                "aggregator": aggregator, "clients": clients, "local_aggs": local_aggs,
                "history": history,
            })
