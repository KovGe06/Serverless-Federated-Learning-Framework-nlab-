
import gzip, math, os, random, struct


def linear_payload(n=200, seed=0, **_):
    rng = random.Random(seed)
    return {"data": [[x * 0.1, 2.0 * x * 0.1 + 5.0 + rng.gauss(0, 0.3)] for x in range(n)]}


def trajectory_payload(n=200, seed=0, **_):
    """10 pozíciós 2D trajektória sorozat, következő pozíció a cél."""
    rng = random.Random(seed)
    x, y, h = 0.0, 0.0, rng.uniform(0, 2 * math.pi)
    traj = [(x, y)]
    for _ in range(n + 12):
        h += rng.gauss(0, 0.15)
        x += math.cos(h) + rng.gauss(0, 0.05)
        y += math.sin(h) + rng.gauss(0, 0.05)
        traj.append((x, y))
    data = []
    for i in range(min(n, len(traj) - 11)):
        seq = traj[i:i + 10]
        data.append([c for pos in seq for c in pos] + list(traj[i + 10]))
    return {"data": data}


def pytorch_trajectory_payload(n=200, seed=0, **_):
    """5 timestep × 8 szintetikus képfeature + (x, y) célpont. PyTorch LSTM-hez."""
    rng = random.Random(seed)
    data = [[rng.gauss(0, 1) for _ in range(40)] + [rng.gauss(0, 5), rng.gauss(0, 5)]
            for _ in range(n)]
    return {"data": data}


_MNIST_CACHE = None

def _load_mnist():
    global _MNIST_CACHE
    if _MNIST_CACHE:
        return _MNIST_CACHE
    base = os.path.join(os.path.dirname(__file__), "demo", "mnist_data")
    with gzip.open(os.path.join(base, "train-images-idx3-ubyte.gz"), "rb") as f:
        _, n, rows, cols = struct.unpack(">4I", f.read(16))
        images = [[b / 255.0 for b in f.read(rows * cols)] for _ in range(n)]
    with gzip.open(os.path.join(base, "train-labels-idx1-ubyte.gz"), "rb") as f:
        _, n = struct.unpack(">2I", f.read(8))
        labels = list(f.read(n))
    _MNIST_CACHE = (images, labels)
    return _MNIST_CACHE

def mnist_payload(n=200, seed=0, **_):
    """784-dimenziós MNIST képek + osztálycímke. Valós adatból tölt."""
    images, labels = _load_mnist()
    rng  = random.Random(seed)
    idxs = rng.sample(range(len(images)), min(n, len(images)))
    return {"data": [[images[i], labels[i]] for i in idxs]}


def resnet_payload(n=200, seed=0, round_num=0, n_clients=4, **_):
    return {"epochs": 3, "batch_size": 32, "num_clients": n_clients, "round_idx": round_num + 1}


PAYLOAD_GENERATORS = {
    "linear_regression":  linear_payload,
    "neural_trajectory":  trajectory_payload,
    "pytorch_trajectory": pytorch_trajectory_payload,
    "mnist_model":        mnist_payload,
    "ResNet_model":       resnet_payload,
}
