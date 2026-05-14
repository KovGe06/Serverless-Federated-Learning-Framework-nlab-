from abc import ABC, abstractmethod
from typing import Any, Dict

class FLModel(ABC):

    def __init__(self) -> None:
        self.weights: Dict[str, Any] = {}

    @abstractmethod
    def initialize(self) -> None:
        """Inicailáció"""
        pass

    @abstractmethod
    def train(self, payload: Dict[str, Any]) -> None:
        """Tanítás"""
        pass

    @abstractmethod
    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """kiértékelés"""
        pass

    def get_weights(self) -> Dict[str, Any]:
        return self.weights

    def set_weights(self, weights: Dict[str, Any]) -> None:
        self.weights = weights
