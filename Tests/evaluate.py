#!/usr/bin/env python3
"""A globális modell kiértékelése a tesztadaton (DATA/mot_test), és a viszonyítási alapok.

Futtatás (torch kell hozzá):
    python3 Tests/evaluate.py                 # viszonyítási alapok (30 kör) -> results/baselines.json
    (állandó sebesség, centralizált GRU, csak lokális tanítás 4 és 6 klienssel)
A többi teszt az evaluate_global() függvényt hívja minden kör után.
"""
import json
import os
import statistics
import sys

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "FrameWork"))
from sfl_framework.models.GRUfl import Model
from sfl_framework.trajectories import list_sequences, load_samples, client_samples, OBS_LEN, PRED_LEN

DATA = os.path.join(HERE, "..", "DATA")
TEST_DIR = os.path.join(DATA, "mot_test")
TRAIN_DIR = os.path.join(DATA, "mot_train")

test_by_camera = {}    # a tesztadat kameránként (csak egyszer töltjük be)


def load_test():
    if not test_by_camera:
        for name in list_sequences(TEST_DIR):
            samples = load_samples(TEST_DIR, [name])
            if samples:
                test_by_camera[name] = samples
    return test_by_camera


def evaluate_model(model):
    """ADE/FDE az összes tesztadaton, a torzítás, és a kamerák közti különbség."""
    cameras = load_test()
    all_samples = [s for samples in cameras.values() for s in samples]
    result = model.evaluate({"data": all_samples})

    # kameránként: mennyire egyenletes a modell teljesítménye (fairness)
    ade_per_camera = [model.evaluate({"data": samples})["ade"] for samples in cameras.values()]
    return {
        "test_ade": result["ade"],
        "test_fde": result["fde"],
        "bias_x": result["bias_x"],
        "bias_y": result["bias_y"],
        "camera_ade_std": statistics.pstdev(ade_per_camera),
        "camera_ade_min": min(ade_per_camera),
        "camera_ade_max": max(ade_per_camera),
    }


def evaluate_global():
    """Letölti a globális modellt a gateway-től, és kiértékeli."""
    from common import edge_url
    base, headers = edge_url()
    weights = requests.get(f"{base}/model", headers=headers, timeout=30).json()
    model = Model()
    model.initialize()
    if weights:
        model.set_weights(weights)
    return evaluate_model(model)


def constant_velocity():
    """A legegyszerűbb becslés: a jármű az utolsó elmozdulásával halad tovább."""
    errors, final_errors = [], []
    for samples in load_test().values():
        for s in samples:
            # az utolsó előtti megfigyelt pont (az utolsó mindig (0, 0))
            vx = -s[2 * (OBS_LEN - 2)]
            vy = -s[2 * (OBS_LEN - 2) + 1]
            for step in range(1, PRED_LEN + 1):
                x = s[2 * (OBS_LEN + step - 1)]
                y = s[2 * (OBS_LEN + step - 1) + 1]
                error = ((vx * step - x) ** 2 + (vy * step - y) ** 2) ** 0.5
                errors.append(error)
                if step == PRED_LEN:
                    final_errors.append(error)
    return {"test_ade": statistics.mean(errors), "test_fde": statistics.mean(final_errors)}


def centralized(rounds=30):
    """Ugyanaz a GRU, de az összes tanító adaton egy helyen tanítva (nincs FL).
    Körönként ugyanannyi epoch, mint egy FL körben egy kliensnél."""
    data = load_samples(TRAIN_DIR, list_sequences(TRAIN_DIR))
    model = Model()
    model.initialize()
    history = []
    for r in range(rounds):
        model.train({"data": data})
        result = evaluate_model(model)
        result["round"] = r + 1
        history.append(result)
        print(f"  centralizált {r + 1}. kör: ADE={result['test_ade']:.2f}px FDE={result['test_fde']:.2f}px")
    return history


def local_only(rounds=30, num_clients=6):
    """Nincs FL: minden kliens egyedül, csak a saját adatán tanít (ugyanaz a kamerák
    szerinti felosztás, mint az FL-ben). Körönként a kliensek modelljeinek átlagos
    eredménye a tesztadaton."""
    models = []
    datas = []
    for c in range(1, num_clients + 1):
        model = Model()
        model.initialize()
        models.append(model)
        datas.append(client_samples(TRAIN_DIR, c, num_clients))

    history = []
    for r in range(rounds):
        results = []
        for model, data in zip(models, datas):
            model.train({"data": data})
            results.append(evaluate_model(model))
        # a kliensek átlaga, plusz a legjobb és a legrosszabb kliens
        avg = {key: statistics.mean(res[key] for res in results) for key in results[0]}
        avg["best_client_ade"] = min(res["test_ade"] for res in results)
        avg["worst_client_ade"] = max(res["test_ade"] for res in results)
        avg["round"] = r + 1
        history.append(avg)
        print(f"  csak lokális ({num_clients} kliens) {r + 1}. kör: átl. ADE={avg['test_ade']:.2f}px "
              f"(legjobb {avg['best_client_ade']:.2f}, legrosszabb {avg['worst_client_ade']:.2f})")
    return history


if __name__ == "__main__":
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    cv = constant_velocity()
    print(f"  állandó sebesség: ADE={cv['test_ade']:.2f}px FDE={cv['test_fde']:.2f}px")
    result = {"constant_velocity": cv, "centralized": centralized(rounds),
              # a kísérletekben 4 vagy 6 kliens van, mindkettőhöz kell
              "local_only_4": local_only(rounds, 4), "local_only_6": local_only(rounds, 6)}
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "baselines.json"), "w") as f:
        json.dump(result, f, indent=2)
    print("  mentve: Tests/results/baselines.json")
