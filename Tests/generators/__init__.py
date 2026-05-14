"""Szintetikus adatgenerátorok a különböző trajektória-modellekhez."""
from .linear_generator import linear_data
from .polynomial_generator import polynomial_data
from .kalman_generator import kalman_data
from .constant_velocity_generator import constant_velocity_data
from .neural_trajectory_generator import neural_trajectory_data
from .pytorch_trajectory_generator import pytorch_trajectory_data
from .eth_trajectory_generator import eth_trajectory_data

GENERATORS = {
    "linear_regression":     linear_data,
    "polynomial_regression": polynomial_data,
    "kalman_filter":         kalman_data,
    "constant_velocity":     constant_velocity_data,
    "neural_trajectory":     neural_trajectory_data,
    "pytorch_trajectory":    pytorch_trajectory_data,
    "eth_trajectory":        eth_trajectory_data,
}

__all__ = [
    "linear_data",
    "polynomial_data",
    "kalman_data",
    "constant_velocity_data",
    "neural_trajectory_data",
    "pytorch_trajectory_data",
    "eth_trajectory_data",
    "GENERATORS",
]
