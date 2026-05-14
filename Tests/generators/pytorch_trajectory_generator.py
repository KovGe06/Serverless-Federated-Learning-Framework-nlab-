"""Szintetikus képjellemző-alapú trajektória adatgenerátor (pytorch_trajectory modellhez).

Egy valódi rendszerben egy CNN képenként 8D jellemzővektort adna vissza.
Ez a generátor ezt szimulálja: az objektum 2D pozíciójából véletlenszerű
lineáris vetítéssel képez 8D jellemzőt (+ Gauss-zaj), ahogy egy tanított
CNN is tenné.

Formátum: {"data": [[f1..f40, xT, yT], ...]}
  SEQ_LEN=5 keret × FEATURE_DIM=8 jellemző + 2 célpozíció = 42 float/minta.
"""
import math
import random
from typing import Optional

SEQ_LEN     = 5
FEATURE_DIM = 8
OUTPUT_DIM  = 2


def _make_projection(rng: random.Random, feature_dim: int = FEATURE_DIM):
    """Véletlenszerű, de determinisztikus vetítési mátrix (2 → feature_dim)."""
    return [
        [rng.gauss(0, 1.0) for _ in range(feature_dim)]
        for _ in range(2)
    ]


def _project_position(pos, proj_matrix, rng: random.Random, noise: float):
    """Pozíció → CNN-jellemző szimuláció."""
    x, y = pos
    feat = []
    for j in range(len(proj_matrix[0])):
        val = proj_matrix[0][j] * x + proj_matrix[1][j] * y + rng.gauss(0, noise)
        feat.append(round(val, 5))
    return feat


def pytorch_trajectory_data(
    n_samples: int = 16,
    speed: float = 1.0,
    turn_rate: float = 0.2,
    obs_noise: float = 0.1,
    feat_noise: float = 0.2,
    dt: float = 1.0,
    seed: Optional[int] = None,
) -> dict:
    """Képjellemző-sorozatból álló trajektória mintákat generál.

    Args:
        n_samples:  Minták száma.
        speed:      Mozgás sebessége.
        turn_rate:  Irányváltás erőssége.
        obs_noise:  Mozgás zajtényezője.
        feat_noise: CNN-jellemző szimulált zajja.
        dt:         Időlépés.
        seed:       Random seed.

    Returns:
        {"data": [[frame1_feat..frame5_feat, xT, yT], ...]}
    """
    rng = random.Random(seed)
    proj = _make_projection(rng)   # egyszer generálva, kliensspecifikus CNN-t szimulál

    total_steps = n_samples + SEQ_LEN + 1
    x, y = 0.0, 0.0
    heading = rng.uniform(0, 2 * math.pi)
    traj = [(x, y)]
    for _ in range(total_steps):
        heading += rng.gauss(0, turn_rate)
        x += speed * math.cos(heading) * dt + rng.gauss(0, obs_noise)
        y += speed * math.sin(heading) * dt + rng.gauss(0, obs_noise)
        traj.append((x, y))

    data = []
    available = len(traj) - SEQ_LEN - 1
    starts = rng.sample(range(available), min(n_samples, available))
    for start in starts:
        seq_feats = []
        for step in range(SEQ_LEN):
            pos = traj[start + step]
            seq_feats.extend(_project_position(pos, proj, rng, feat_noise))
        target = list(traj[start + SEQ_LEN])
        sample = seq_feats + [round(v, 5) for v in target]
        data.append(sample)

    return {"data": data}
