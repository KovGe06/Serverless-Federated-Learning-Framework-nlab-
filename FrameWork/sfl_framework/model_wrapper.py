from typing import Any, Dict

from .model import FLModel
from .registry import load_model

#Csomagoló ostály a modellekhez, hogy a node könnyen kezelhesse a különböző modelleket, amiket a registryből betöltünk. A node csak ezt az osztályt használja, így a modellek implementációjától függetlenül működik.
class Model_Wrapper:

    def __init__(self, model_name: str, node_id: str) -> None:
        self.node_id = node_id
        self.model: FLModel = load_model(model_name)
        self.model.initialize()

    def train(self, payload: Dict[str, Any]) -> None:
        self.model.train(payload)

    def evaluate(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.model.evaluate(payload)

    def get_weights(self) -> Dict[str, Any]:
        return self.model.get_weights()

    def set_weights(self, weights: Dict[str, Any]) -> None:
        self.model.set_weights(weights)
