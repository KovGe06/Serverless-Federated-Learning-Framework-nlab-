"""Dense neural network for multi-step trajectory prediction (pure NumPy).

Predicts the next position in a 2D trajectory given the last 10 observed
positions.  Uses two hidden layers with ReLU activations, gradient clipping,
and **fixed-scale** input normalisation for stability across federated rounds.

Architecture::

    Input (20)  →  Dense-48 (ReLU)  →  Dense-48 (ReLU)  →  Output (2)

Parameter count::

    W1: 20×48 = 960   b1: 48
    W2: 48×48 = 2304  b2: 48
    W3: 48×2  =  96   b3:  2
    ─────────────────────────
    Total: 3458 parameters

Data format::

    {"data": [[x1,y1, x2,y2, ..., x10,y10, xT,yT], ...]}

    Each sample: 22 floats — first 20 = input (last 10 positions), last 2 = target.

Normalisation::

    All coordinates divided by COORD_SCALE = 30.0.  This constant covers the
    expected ±30-unit position range for trajectories with speed≈1 over 20+
    steps.  Using a *fixed* scale (not per-batch statistics) ensures that the
    normalisation is identical on every client and every round, so aggregated
    weights remain interpretable across federated rounds.
"""
import numpy as np
from typing import Any, Dict, List

from sfl_framework.model import FLModel

INPUT_DIM   = 20
HIDDEN1     = 48
HIDDEN2     = 48
OUTPUT_DIM  = 2
MAX_GRAD    = 1.0     
COORD_SCALE = 30.0   


class Model(FLModel):
    LR     = 0.005
    EPOCHS = 30

    def initialize(self) -> None:
        rng = np.random.default_rng(seed=42)
        he  = lambda fi, shape: rng.standard_normal(shape) * np.sqrt(2.0 / fi)
        self.weights = {
            "W1": he(INPUT_DIM, (INPUT_DIM, HIDDEN1)).tolist(),
            "b1": np.zeros(HIDDEN1).tolist(),
            "W2": he(HIDDEN1,   (HIDDEN1,  HIDDEN2)).tolist(),
            "b2": np.zeros(HIDDEN2).tolist(),
            "W3": he(HIDDEN2,   (HIDDEN2,  OUTPUT_DIM)).tolist(),
            "b3": np.zeros(OUTPUT_DIM).tolist(),
            "_data_count": 0,
        }

    def _params(self):
        w = self.weights
        return (
            np.array(w["W1"], dtype=np.float64),
            np.array(w["b1"], dtype=np.float64),
            np.array(w["W2"], dtype=np.float64),
            np.array(w["b2"], dtype=np.float64),
            np.array(w["W3"], dtype=np.float64),
            np.array(w["b3"], dtype=np.float64),
        )

    def _weights_ok(self) -> bool:
        for k, v in self.weights.items():
            if k.startswith("_"):
                continue
            arr = np.asarray(v, dtype=np.float64)
            if not np.all(np.isfinite(arr)):
                return False
        return True

    @staticmethod
    def _forward(X, W1, b1, W2, b2, W3, b3):
        h1  = np.maximum(0.0, X @ W1 + b1)
        h2  = np.maximum(0.0, h1 @ W2 + b2)
        out = h2 @ W3 + b3
        return h1, h2, out

    @staticmethod
    def _clip(arr):
        return np.clip(arr, -MAX_GRAD, MAX_GRAD)


    def train(self, payload: Dict[str, Any]) -> None:
        if not self._weights_ok():
            print("WARN: neural_trajectory – sérült súlyok, újrainicializálás", flush=True)
            self.initialize()

        raw = payload.get("data", [])
        samples = [
            s for s in raw
            if isinstance(s, (list, tuple)) and len(s) >= INPUT_DIM + OUTPUT_DIM
        ]
        if not samples:
            return

        data = np.array(samples, dtype=np.float64)
        X_raw = data[:, :INPUT_DIM]
        Y_raw = data[:, INPUT_DIM : INPUT_DIM + OUTPUT_DIM]

        # Fixed-scale normalisation (same constant on every client every round)
        X = X_raw / COORD_SCALE
        Y = Y_raw / COORD_SCALE

        W1, b1, W2, b2, W3, b3 = self._params()
        n  = len(X)
        lr = self.LR

        for _ in range(self.EPOCHS):
            h1, h2, pred = self._forward(X, W1, b1, W2, b2, W3, b3)

            dout = 2.0 * (pred - Y) / n

            dW3 = self._clip(h2.T @ dout)
            db3 = self._clip(dout.sum(axis=0))

            dh2 = (dout @ W3.T) * (h2 > 0)
            dW2 = self._clip(h1.T @ dh2)
            db2 = self._clip(dh2.sum(axis=0))

            dh1 = (dh2 @ W2.T) * (h1 > 0)
            dW1 = self._clip(X.T @ dh1)
            db1 = self._clip(dh1.sum(axis=0))

            W1 -= lr * dW1;  b1 -= lr * db1
            W2 -= lr * dW2;  b2 -= lr * db2
            W3 -= lr * dW3;  b3 -= lr * db3

        # Safety: clip weights to prevent slow drift
        for arr in [W1, b1, W2, b2, W3, b3]:
            np.clip(arr, -10.0, 10.0, out=arr)

        self.weights.update({
            "W1": W1.tolist(), "b1": b1.tolist(),
            "W2": W2.tolist(), "b2": b2.tolist(),
            "W3": W3.tolist(), "b3": b3.tolist(),
            "_data_count": int(self.weights.get("_data_count", 0)) + n,
        })


    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raw = payload.get("data", [])
        samples = [
            s for s in raw
            if isinstance(s, (list, tuple)) and len(s) >= INPUT_DIM + OUTPUT_DIM
        ]
        if not samples or not self._weights_ok():
            return {"mse": 0.0, "rmse": 0.0, "param_count": self._count_params()}

        data  = np.array(samples, dtype=np.float64)
        X_raw = data[:, :INPUT_DIM]
        Y_raw = data[:, INPUT_DIM : INPUT_DIM + OUTPUT_DIM]

        X = X_raw / COORD_SCALE
        _, _, pred_n = self._forward(X, *self._params())
        pred = pred_n * COORD_SCALE   # denormalise

        mse  = float(np.mean((pred - Y_raw) ** 2))
        rmse = float(np.sqrt(mse)) if mse >= 0 else 0.0
        if not np.isfinite(mse):
            mse, rmse = 0.0, 0.0
        return {
            "mse":         round(mse,  4),
            "rmse":        round(rmse, 4),
            "param_count": self._count_params(),
        }

    def _count_params(self) -> int:
        total = 0
        for k, v in self.weights.items():
            if k.startswith("_"):
                continue
            total += np.asarray(v).size
        return total
