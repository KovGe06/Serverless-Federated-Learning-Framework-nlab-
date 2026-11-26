import os
import time

from common import Model, TRAIN_DIR, list_sequences, load_samples, load_test, evaluate, save

ROUNDS = int(os.getenv("ROUNDS", "30"))

train_data = load_samples(TRAIN_DIR, list_sequences(TRAIN_DIR))
test_data = load_test()

model = Model()
model.initialize()
history = []
for r in range(1, ROUNDS + 1):
    start = time.time()
    model.train({"data": train_data})
    result = evaluate(model, test_data)
    result["round"] = r
    result["time"] = time.time() - start
    history.append(result)
    print(f"centralizált {r}. kör: ADE={result['ade']:.2f}  FDE={result['fde']:.2f}  {result['time']:.1f} s")

save("centralized.json", history)
