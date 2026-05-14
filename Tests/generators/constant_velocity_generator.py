"""2D állandó sebességű trajektória adatgenerátor (constant_velocity modellhez).

Generál: x(t) = x0 + vx*t + zaj,  y(t) = y0 + vy*t + zaj
Formátum: {"data": [[t0, x0, y0], [t1, x1, y1], ...]}
"""
import random


def constant_velocity_data(
    n_samples: int = 12,
    x0: float = 0.0,
    y0: float = 0.0,
    vx: float = 1.5,
    vy: float = 2.0,
    noise: float = 0.3,
    dt: float = 1.0,
    seed: int | None = None,
) -> dict:
    """2D trajektória-megfigyeléseket generál a constant_velocity modellhez.

    Args:
        n_samples: Megfigyelések száma.
        x0, y0: Kezdeti pozíció.
        vx, vy: Valódi sebesség (x és y tengelyen).
        noise: Pozíció-mérési zaj szórása.
        dt: Időlépés.
        seed: Random seed a reprodukálhatósághoz.

    Returns:
        {"data": [[t, x, y], ...]}
    """
    rng = random.Random(seed)
    data = []
    for i in range(n_samples):
        t = round(i * dt, 4)
        x = x0 + vx * t + rng.gauss(0, noise)
        y = y0 + vy * t + rng.gauss(0, noise)
        data.append([t, round(x, 4), round(y, 4)])
    return {"data": data}
