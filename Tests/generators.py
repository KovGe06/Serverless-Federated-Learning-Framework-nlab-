import random


def linear_payload(n=200, seed=0, **_):
    """Lineáris regresszióhoz: y = 2x + 5 + zaj, az adat a kérésben megy."""
    rng = random.Random(seed)
    return {"data": [[x * 0.1, 2.0 * x * 0.1 + 5.0 + rng.gauss(0, 0.3)] for x in range(n)]}


def gru_payload(n=200, seed=0, n_clients=4, **_):
    """Jármű trajektória: nem küldünk adatot, a kliens a saját
    kamerafelvételeit tölti be (DATA/mot_train). Csak a kliensszám kell."""
    return {"num_clients": n_clients}


PAYLOAD_GENERATORS = {
    "GRUfl": gru_payload,
    "linear_regression": linear_payload,
}
