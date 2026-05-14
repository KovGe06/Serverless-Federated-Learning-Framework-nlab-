"""Szintetikus 2D trajektória adatgenerátor a neural_trajectory modellhez.

Trajektória: állandó sebességű mozgás + Gauss-zaj, ívekben kanyaroghat.

Formátum: {"data": [[x1,y1,...,x10,y10, xT,yT], ...]}
Azaz minden minta 22 float: 10 előző pozíció (input) + 1 célpozíció (target).
"""
import math
import random
from typing import Optional


def neural_trajectory_data(
    n_samples: int = 200,
    seq_len: int = 10,
    speed: float = 1.0,
    turn_rate: float = 0.15,
    noise: float = 0.05,
    dt: float = 1.0,
    seed: Optional[int] = None,
) -> dict:
    """Trajektória-szekvencia mintákat generál a neural_trajectory modellnek.

    Args:
        n_samples:  Hány (input_seq, target) pár kerüljön a payload-ba.
        seq_len:    Bemeneti szekvencia hossza (default 10 = INPUT_DIM/2).
        speed:      Mozgás sebessége (lépésenként).
        turn_rate:  Irányváltás erőssége radián/lépés (kanyarhoz).
        noise:      Megfigyelési zaj szórása.
        dt:         Időlépés (szimulációs).
        seed:       Reprodukálhatóság.

    Returns:
        {"data": [[x1,y1,...,x10,y10,xT,yT], ...]}
    """
    rng = random.Random(seed)

    # Hosszabb trajektória generálása, amiből szekvenciákat vágunk ki
    total_steps = n_samples + seq_len + 1
    x, y = 0.0, 0.0
    heading = rng.uniform(0, 2 * math.pi)
    traj = [(x, y)]
    for _ in range(total_steps):
        heading += rng.gauss(0, turn_rate)
        x += speed * math.cos(heading) * dt + rng.gauss(0, noise)
        y += speed * math.sin(heading) * dt + rng.gauss(0, noise)
        traj.append((x, y))

    # Szekvenciák kimetszése
    data = []
    available = len(traj) - seq_len - 1
    starts = rng.sample(range(available), min(n_samples, available))
    for start in starts:
        seq = traj[start : start + seq_len]
        target = traj[start + seq_len]
        flat = [coord for pos in seq for coord in pos] + list(target)
        data.append([round(v, 5) for v in flat])

    return {"data": data}
