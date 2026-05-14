"""Valós ETH/UCY gyalogos trajektória generátor a neural_trajectory modellhez.

Adatformátum (ETH/UCY standard):
    Tabulátorral elválasztott sorok:  frame_id  ped_id  x  y
    (néhány fájlban  frame_id  ped_id  x  z  – a z-t y-ként kezeljük)

Adatok megszerzése (egyszer kell):
    1. ETH Walking Pedestrians:
         wget https://data.vision.ee.ethz.ch/cvl/aem/ewap_dataset_full.tgz
         tar xf ewap_dataset_full.tgz
         cp ewap_dataset_full/seq_eth/obsmat.txt  Tests/data/eth/biwi_eth.txt
         cp ewap_dataset_full/seq_hotel/obsmat.txt Tests/data/eth/biwi_hotel.txt
    2. UCY (Zara / Students / Crowds):
         A .txt fájlokat másold be a  Tests/data/eth/  könyvtárba.

Ha nincs valódi adat → automatikus gazdag szintetikus fallback
(sok independent trajektória, nem egyetlen folyamatos séta).

Kimeneti formátum:
    {"data": [[x1,y1, x2,y2, ..., x10,y10, xT,yT], ...]}
    22 float/minta: 10 × (x,y) input + 1 × (x,y) target
"""
import math
import os
import random
from pathlib import Path
from typing import Optional

SEQ_LEN    = 10          # input szekvencia hossza (lépések száma)
OUTPUT_DIM = 2           # céldimenzió (x, y)

# ETH/UCY fájlok alapértelmezett helye
_DEFAULT_DATA_DIR = Path(__file__).parent.parent / "data" / "eth"


# ─────────────────────────── valós adat betöltés ─────────────────────────────

def _load_eth_file(path: Path) -> dict[int, list[tuple[float, float]]]:
    """ETH/UCY obsmat.txt → {ped_id: [(x,y), ...] time-sorted} szótár.

    obsmat.txt formátum (8 oszlop):
        frame_id  ped_id  pos_x  pos_z  pos_y  vel_x  vel_z  vel_y
    2D pozíció: pos_x (oszlop 2) és pos_y (oszlop 4).
    """
    raw: dict[int, list[tuple[int, float, float]]] = {}
    with open(path) as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            try:
                frame  = int(float(parts[0]))
                ped_id = int(float(parts[1]))
                x      = float(parts[2])
                y      = float(parts[4])   # pos_y, nem pos_z
            except ValueError:
                continue
            raw.setdefault(ped_id, []).append((frame, x, y))

    return {
        pid: [(x, y) for _, x, y in sorted(entries)]
        for pid, entries in raw.items()
        if len(entries) >= SEQ_LEN + 1     # legalább 1 tanítható ablak kell
    }


def _trajectories_to_samples(
    trajectories: dict[int, list[tuple[float, float]]],
    n_samples: int,
    rng: random.Random,
) -> list[list[float]]:
    """Trajektóriákból csúszóablakos mintákat vág ki."""
    # Minden trajektóriából az összes lehetséges ablak
    all_windows: list[list[float]] = []
    for traj in trajectories.values():
        for start in range(len(traj) - SEQ_LEN):
            seq    = traj[start : start + SEQ_LEN]
            target = traj[start + SEQ_LEN]
            flat   = [coord for pos in seq for coord in pos] + list(target)
            all_windows.append([round(v, 5) for v in flat])

    if not all_windows:
        return []

    k = min(n_samples, len(all_windows))
    return rng.sample(all_windows, k)


# ──────────────────────── gazdag szintetikus fallback ────────────────────────

def _generate_one_trajectory(
    rng: random.Random,
    length: int,
    pattern: str,
) -> list[tuple[float, float]]:
    """Egyetlen independent trajektóriát generál különböző mintázatokkal."""
    x, y    = rng.uniform(-20, 20), rng.uniform(-20, 20)
    heading = rng.uniform(0, 2 * math.pi)
    speed   = rng.uniform(0.5, 2.0)
    noise   = rng.uniform(0.02, 0.1)
    traj    = [(x, y)]

    for i in range(length):
        if pattern == "straight":
            heading += rng.gauss(0, 0.02)
        elif pattern == "curved":
            heading += rng.gauss(0, 0.2)
        elif pattern == "uturn":
            heading += 0.15 + rng.gauss(0, 0.05)
        elif pattern == "zigzag":
            heading += (0.4 if (i // 5) % 2 == 0 else -0.4) + rng.gauss(0, 0.05)
        else:  # random
            heading += rng.gauss(0, 0.12)

        x += speed * math.cos(heading) + rng.gauss(0, noise)
        y += speed * math.sin(heading) + rng.gauss(0, noise)
        traj.append((x, y))

    return traj


def _rich_synthetic_data(
    n_samples: int,
    seed: Optional[int],
) -> list[list[float]]:
    """Sok independent trajektóriából vág mintákat – sokkal jobb eloszlás mint
    egyetlen folyamatos séta."""
    rng      = random.Random(seed)
    patterns = ["straight", "curved", "uturn", "zigzag", "random"]
    traj_len = SEQ_LEN + 2       # egy trajektóriából 1-2 ablak elég

    # Annyi independent trajektóriát generálunk, amennyi n_samples mintát ad
    n_traj   = math.ceil(n_samples / 2) + 10
    windows: list[list[float]] = []

    for i in range(n_traj):
        pattern = patterns[i % len(patterns)]
        traj    = _generate_one_trajectory(rng, traj_len, pattern)
        for start in range(len(traj) - SEQ_LEN):
            seq    = traj[start : start + SEQ_LEN]
            target = traj[start + SEQ_LEN]
            flat   = [coord for pos in seq for coord in pos] + list(target)
            windows.append([round(v, 5) for v in flat])

    k = min(n_samples, len(windows))
    return rng.sample(windows, k)


# ─────────────────────────────── fő generátor ────────────────────────────────

def eth_trajectory_data(
    n_samples:  int           = 200,
    client_idx: Optional[int] = None,
    n_clients:  int           = 4,
    data_dir:   Optional[str] = None,
    seed:       Optional[int] = None,
) -> dict:
    """ETH/UCY valós trajektória adatokat ad vissza (vagy gazdag szintetikus
    helyettesítőt, ha nincs valódi adat).

    Kliensek közötti felosztás:
      - Valódi adat: pedestrian ID mod n_clients  → természetes Non-IID
      - Szintetikus: seed alapú determinisztikus felosztás

    Ha client_idx nincs megadva, a seed utolsó néhány bitjéből vezeti le
    (seed % n_clients), így a meglévő generator_fn(n_samples, seed=...) hívás
    is helyes Non-IID eloszlást ad.

    Args:
        n_samples:  Kért minták száma.
        client_idx: Kliens sorszáma (0-tól n_clients-1-ig).
                    Ha None, seed % n_clients alapján automatikus.
        n_clients:  Kliensek teljes száma.
        data_dir:   ETH/UCY .txt fájlokat tartalmazó könyvtár.
                    Ha None → Tests/data/eth/ alapértelmezett.
        seed:       Random seed.

    Returns:
        {"data": [[x1,y1,...,x10,y10,xT,yT], ...], "source": "real"|"synthetic",
         "n_trajectories": int, "n_pedestrians": int}
    """
    if client_idx is None:
        client_idx = (seed or 0) % n_clients

    rng      = random.Random(seed)
    base_dir = Path(data_dir) if data_dir else _DEFAULT_DATA_DIR

    # ── valódi adat betöltése, ha elérhető ──────────────────────────────────
    if base_dir.exists():
        txt_files = list(base_dir.rglob("obsmat.txt"))
        if txt_files:
            all_traj: dict[int, list[tuple[float, float]]] = {}
            for f in txt_files:
                for pid, traj in _load_eth_file(f).items():
                    all_traj[pid] = traj   # ped_id globálisan egyedi legyen

            # Non-IID felosztás: ped_id mod n_clients
            client_traj = {
                pid: traj
                for pid, traj in all_traj.items()
                if pid % n_clients == client_idx
            }

            samples = _trajectories_to_samples(client_traj, n_samples, rng)

            if samples:
                return {
                    "data":           samples,
                    "source":         "real",
                    "n_trajectories": len(client_traj),
                    "n_pedestrians":  len(client_traj),
                }

    # ── szintetikus fallback ─────────────────────────────────────────────────
    # Kliensenkénti eltérő seed → Non-IID
    client_seed = (seed or 0) * 100 + client_idx
    samples = _rich_synthetic_data(n_samples, client_seed)

    return {
        "data":           samples,
        "source":         "synthetic",
        "n_trajectories": len(samples),
        "n_pedestrians":  0,
    }
