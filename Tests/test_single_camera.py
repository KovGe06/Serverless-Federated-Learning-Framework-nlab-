import os

from common import Model, TRAIN_DIR, list_sequences, load_samples, load_test, evaluate, save

# Centralizált tanítás, de csak egyetlen felvétel (egy kamera) adatán.
# Minden tanító felvételre külön lefut, így látszik, mennyit ér egy kliens a saját adatával egyedül.
ROUNDS = int(os.getenv("ROUNDS", "30"))

test_data = load_test()
results = []
histories = []
for seq in list_sequences(TRAIN_DIR):
    train_data = load_samples(TRAIN_DIR, [seq])
    if not train_data:
        continue
    model = Model()
    model.initialize()
    history = []
    for r in range(1, ROUNDS + 1):
        model.train({"data": train_data})
        result = evaluate(model, test_data)
        history.append({"round": r, "ade": result["ade"], "fde": result["fde"]})
    histories.append({"sequence": seq, "samples": len(train_data), "history": history})
    result["sequence"] = seq
    result["samples"] = len(train_data)
    results.append(result)
    print(f"{seq}: {len(train_data)} minta  ADE={result['ade']:.2f}  FDE={result['fde']:.2f}")

save("single_camera.json", results)
save("single_camera_history.json", histories)   # körönként, az ábrákhoz
