"""
Valódi MNIST adatok letöltése és előkészítése az SFL demo-hoz.
Használat: python3 mnist_real_data.py  (első futáskor letölti az adatokat)
"""
import random
from pathlib import Path
from typing import List, Tuple
import numpy as np

def load_mnist() -> Tuple[List, List]:
    """Letölti és visszaadja a valódi MNIST adatokat."""
    try:
        import struct, gzip, urllib.request, os

        data_dir = Path(__file__).parent / "mnist_data"
        data_dir.mkdir(exist_ok=True)
        
        base_url = "https://storage.googleapis.com/cvdf-datasets/mnist/"
        files = {
            "train_images": "train-images-idx3-ubyte.gz",
            "train_labels": "train-labels-idx1-ubyte.gz",
            "test_images":  "t10k-images-idx3-ubyte.gz",
            "test_labels":  "t10k-labels-idx1-ubyte.gz",
        }

        def download(filename):
            path = data_dir / filename
            if not path.exists():
                print(f"  Letöltés: {filename}...")
                urllib.request.urlretrieve(base_url + filename, path)
            return path

        def read_images(path):
            with gzip.open(path, 'rb') as f:
                _, n, rows, cols = struct.unpack('>IIII', f.read(16))
                return np.frombuffer(f.read(), dtype=np.uint8).reshape(n, rows, cols) / 255.0

        def read_labels(path):
            with gzip.open(path, 'rb') as f:
                struct.unpack('>II', f.read(8))
                return np.frombuffer(f.read(), dtype=np.uint8)

        print("MNIST adatok betöltése...")
        train_images = read_images(download(files["train_images"]))
        train_labels = read_labels(download(files["train_labels"]))
        test_images  = read_images(download(files["test_images"]))
        test_labels  = read_labels(download(files["test_labels"]))

        train_data = list(zip(train_images, train_labels.tolist()))
        test_data  = list(zip(test_images,  test_labels.tolist()))

        print(f"Train: {len(train_data)}, Test: {len(test_data)}")
        return train_data, test_data

    except Exception as e:
        print(f"Letöltés sikertelen ({e}), szintetikus adatokra visszaállás...")
        from mnist_demo import generate_synthetic_mnist
        data = generate_synthetic_mnist(2000)
        return data[:1600], data[1600:]