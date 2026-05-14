"""Constant-velocity 2D trajectory model.

Estimates velocity (vx, vy) and initial position (x0, y0) from a sequence
of timestamped 2D position observations using least-squares regression.

Motion model: x(t) = x0 + vx*t,  y(t) = y0 + vy*t

Data format::

    {"data": [[t0, x0, y0], [t1, x1, y1], ...]}

Weights::

    {"vx": float, "vy": float, "x0": float, "y0": float, "_data_count": int}
"""
from typing import Any, Dict, List

from sfl_framework.model import FLModel


def _least_squares_line(points):
    """Fit f(t) = a + b*t to points [(t, val), ...].  Returns (intercept, slope)."""
    n = len(points)
    if n == 0:
        return 0.0, 0.0
    sum_t = sum(p[0] for p in points)
    sum_v = sum(p[1] for p in points)
    sum_t2 = sum(p[0] ** 2 for p in points)
    sum_tv = sum(p[0] * p[1] for p in points)
    denom = n * sum_t2 - sum_t ** 2
    if abs(denom) < 1e-12:
        return sum_v / n, 0.0
    slope = (n * sum_tv - sum_t * sum_v) / denom
    intercept = (sum_v - slope * sum_t) / n
    return intercept, slope


class Model(FLModel):
    """Federated constant-velocity 2D trajectory estimator."""

    def initialize(self) -> None:
        self.weights = {"vx": 0.0, "vy": 0.0, "x0": 0.0, "y0": 0.0, "_data_count": 0}

    def train(self, payload: Dict[str, Any]) -> None:
        samples: List[List[float]] = payload.get("data", [])
        if not samples or not isinstance(samples[0], (list, tuple)) or len(samples[0]) < 3:
            return

        t_x = [(float(p[0]), float(p[1])) for p in samples]
        t_y = [(float(p[0]), float(p[2])) for p in samples]

        x0, vx = _least_squares_line(t_x)
        y0, vy = _least_squares_line(t_y)

        # Blend with previous estimate (running average across rounds)
        prev_count = int(self.weights.get("_data_count", 0))
        n = len(samples)
        alpha = n / (prev_count + n) if prev_count + n > 0 else 1.0

        self.weights["vx"] = (1 - alpha) * self.weights["vx"] + alpha * vx
        self.weights["vy"] = (1 - alpha) * self.weights["vy"] + alpha * vy
        self.weights["x0"] = (1 - alpha) * self.weights["x0"] + alpha * x0
        self.weights["y0"] = (1 - alpha) * self.weights["y0"] + alpha * y0
        self.weights["_data_count"] = prev_count + n

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        samples: List[List[float]] = payload.get("data", [])
        if not samples or not isinstance(samples[0], (list, tuple)) or len(samples[0]) < 3:
            return {"mse": 0.0}
        vx = self.weights["vx"]
        vy = self.weights["vy"]
        x0 = self.weights["x0"]
        y0 = self.weights["y0"]
        mse = sum(
            (x0 + vx * float(p[0]) - float(p[1])) ** 2 + (y0 + vy * float(p[0]) - float(p[2])) ** 2
            for p in samples
        ) / len(samples)
        rmse = mse ** 0.5
        return {"mse": round(mse, 6), "rmse": round(rmse, 6), "param_count": 4}
