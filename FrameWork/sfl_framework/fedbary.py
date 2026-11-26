import numpy as np
import ot
from scipy.stats import median_abs_deviation

T = 0.5


def transport(a_points, b_points):
    cost = ot.dist(a_points, b_points)
    a = ot.unif(len(a_points))
    b = ot.unif(len(b_points))
    plan, log = ot.emd(a, b, cost, numItermax=1000000, log=True)
    return plan, np.sqrt(np.sum(plan * cost)), log["u"]


def distance(a_points, b_points):
    plan, dist, duals = transport(a_points, b_points)
    return dist


def interpolate(a_points, b_points, t=T):
    plan, dist, duals = transport(a_points, b_points)
    partner = len(a_points) * plan @ b_points
    return (1 - t) * a_points + t * partner


def client_distance(points, gamma):
    eta_p = interpolate(points, gamma)
    w_p_eta = np.sqrt(np.mean(np.sum((points - eta_p) ** 2, axis=1)))
    return eta_p, w_p_eta + distance(eta_p, gamma)


def server_distance(q_points, gamma):
    eta_q = interpolate(gamma, q_points)
    return eta_q, distance(q_points, eta_q) + distance(eta_q, gamma)


def update_gamma(eta_p, eta_q):
    return interpolate(eta_q, eta_p)


def update_barycenter(q_points, gammas):
    new_q = np.zeros(q_points.shape)
    for gamma in gammas:
        plan, dist, duals = transport(q_points, gamma)
        new_q += len(q_points) * plan @ gamma
    return new_q / len(gammas)


def calibrated_gradient(points, eta_q):
    plan, dist, f = transport(points, eta_q)
    return f - (np.sum(f) - f) / (len(f) - 1)


def suspicious(points, eta_q, k):
    grad = calibrated_gradient(points, eta_q)
    limit = np.median(grad) + k * median_abs_deviation(grad)
    return np.where(grad > limit)[0].tolist()


def random_points(count, dim, seed):
    rng = np.random.default_rng(seed)
    return rng.normal(0, 1, (count, dim))
