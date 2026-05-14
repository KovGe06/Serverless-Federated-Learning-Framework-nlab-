"""Single-feature linear regression model plugin.

Trains y = slope * x + bias via mini-batch gradient descent.

Expected payload format::

    {"data": [[x1, y1], [x2, y2], ...]}

Weights::

    {"slope": [float], "bias": float}
"""

from typing import Any, Dict, List

from sfl_framework.model import FLModel


class Model(FLModel):
    """Federated linear regression: y = slope * x + bias.

    Uses mini-batch gradient descent with a fixed learning rate.
    On each ``train()`` call the weights are updated in-place so
    subsequent rounds accumulate from the latest global model.
    """

    LEARNING_RATE: float = 0.01

    def initialize(self) -> None:
        self.weights = {"slope": [0.0], "bias": 0.0}

    def train(self, payload: Dict[str, Any]) -> None:
        samples: List[List[float]] = payload.get("data", [])
        if not samples or not isinstance(samples[0], (list, tuple)):
            return

        slope: float = self.weights["slope"][0]
        bias: float = self.weights["bias"]
        n = len(samples)

        # Gradient of MSE loss w.r.t. slope and bias
        d_slope = sum(2.0 * (slope * x + bias - y) * x for x, y in samples) / n
        d_bias  = sum(2.0 * (slope * x + bias - y)     for x, y in samples) / n

        self.weights["slope"] = [slope - self.LEARNING_RATE * d_slope]
        self.weights["bias"]  =  bias  - self.LEARNING_RATE * d_bias

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        samples: List[List[float]] = payload.get("data", [])
        slope: float = self.weights["slope"][0]
        bias: float  = self.weights["bias"]

        if not samples or not isinstance(samples[0], (list, tuple)):
            return {"mse": 0.0, "weights": self.weights}

        mse = sum((slope * x + bias - y) ** 2 for x, y in samples) / len(samples)
        rmse = mse ** 0.5
        return {"mse": round(mse, 6), "rmse": round(rmse, 6), "param_count": 2}
