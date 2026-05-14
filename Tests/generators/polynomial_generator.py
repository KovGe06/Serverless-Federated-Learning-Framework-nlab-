"""Másodfokú trajektória adatgenerátor (polynomial_regression modellhez).

Generál: y = a*x^2 + b*x + c + zaj
Formátum: {"data": [[x0, y0], [x1, y1], ...]}
"""
import random


def polynomial_data(
    n_samples: int = 12,
    a: float = 0.3,
    b: float = -2.0,
    c: float = 10.0,
    noise: float = 0.8,
    x_start: float = -5.0,
    x_end: float = 5.0,
    seed: int | None = None,
) -> dict:
    """Parabolikus (másodfokú) mintákat generál a polynomial_regression modellhez.

    Args:
        n_samples: Minták száma.
        a, b, c: Polinom együtthatók (y = a*x^2 + b*x + c).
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
        y = a * x * x + b * x + c + rng.gauss(0, noise)
        data.append([round(x, 4), round(y, 4)])
    return {"data": data}
