"""Lineáris trajektória adatgenerátor (linear_regression modellhez).

Generál: y = slope*x + bias + zaj
Formátum: {"data": [[x0, y0], [x1, y1], ...]}
"""
import random


def linear_data(
    n_samples: int = 10,
    slope: float = 2.0,
    bias: float = 5.0,
    noise: float = 0.5,
    x_start: float = 0.0,
    x_end: float = 10.0,
    seed: int | None = None,
) -> dict:
    """Lineáris mintákat generál a linear_regression modell számára.

    Args:
        n_samples: Minták száma.
        slope: Az egyenes meredeksége.
        bias: Az egyenes tengelymetszetje.
        noise: Gaussian zaj szórása.
        x_start, x_end: Az x tartomány.
        seed: Random seed a reprodukálhatósághoz.

    Returns:
        {"data": [[x, y], ...]}
    """
    rng = random.Random(seed)
    step = (x_end - x_start) / max(n_samples - 1, 1)
    data = []
    for i in range(n_samples):
        x = x_start + i * step
        y = slope * x + bias + rng.gauss(0, noise)
        data.append([round(x, 4), round(y, 4)])
    return {"data": data}
