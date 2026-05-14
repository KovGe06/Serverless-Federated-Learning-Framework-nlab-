import sys
import time
import random
import numpy as np
from pathlib import Path
from typing import Dict, List, Any, Tuple

framework_dir = Path(__file__).parent.parent / "FrameWork"
sys.path.insert(0, str(framework_dir))
sys.path.insert(0, str(Path(__file__).parent))

from sfl_framework.model_wrapper import FederatedNode
from sfl_framework.aggregators.fed_avg import Aggregator as FedAvgAggregator


class MNISTClientSimulator:
    def __init__(self, client_id: str, mnist_data: List[Tuple[np.ndarray, int]]):
        self.client_id = client_id
        self.node = FederatedNode("mnist_model", client_id)
        self.local_data = mnist_data

    def train(self, rounds: int = 1, batch_size: int = 64) -> Dict[str, Any]:
        for _ in range(rounds):
            batch = random.sample(self.local_data, min(batch_size, len(self.local_data)))
            payload = {"data": [[f.flatten().tolist(), l] for f, l in batch]}
            self.node.train(payload)
        return self.node.get_weights()

    def evaluate(self, test_data) -> Dict[str, Any]:
        payload = {"data": [[f.flatten().tolist(), l] for f, l in test_data]}
        return self.node.evaluate(payload)

    def update_global_model(self, global_weights: Dict[str, Any]) -> None:
        self.node.set_weights(global_weights)


def run_mnist_demo():
    print("🚀 SFL Framework - MNIST Digit Classification Demo")
    print("=" * 60)

    from mnist_real_data import load_mnist
    train_data, test_data = load_mnist()
    random.shuffle(train_data)

    per_client = len(train_data) // 4
    client_data = [train_data[i*per_client:(i+1)*per_client] for i in range(4)]

    clients = [MNISTClientSimulator(f"client-{i+1}", client_data[i]) for i in range(4)]
    aggregator = FedAvgAggregator()

    print(f"{len(clients)} kliens")
    print(f"Adat kliensenkét: {per_client} minta")
    print(f"Teszt adat: {len(test_data)} minta\n")

    num_rounds = 20
    local_epochs = 10
    batch_size = 64
    eval_samples = 500

    for round_num in range(1, num_rounds + 1):
        round_start = time.time()
        print(f"Round {round_num}/{num_rounds}")

        local_weights = []
        for client in clients:
            print(f"  🏋️  Training {client.client_id}...", end=" ", flush=True)
            t = time.time()
            weights = client.train(rounds=local_epochs, batch_size=batch_size)
            print(f"({time.time()-t:.1f}s)")
            local_weights.append(weights)

        print("Aggregálás...")
        global_weights = aggregator.aggregate(local_weights)

        for client in clients:
            client.update_global_model(global_weights)

        test_results = [client.evaluate(test_data[:eval_samples]) for client in clients]
        avg_accuracy = np.mean([r['accuracy'] for r in test_results])
        avg_loss = np.mean([r['loss'] for r in test_results])
        elapsed = time.time() - round_start
        print(f"Round {round_num} – Accuracy: {avg_accuracy:.2f}, Loss: {avg_loss:.2f} ({elapsed:.1f}s)\n")

    print("Demo kész!")


if __name__ == "__main__":
    run_mnist_demo()
