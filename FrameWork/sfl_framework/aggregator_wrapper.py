from typing import Any, Dict, List

from .model import FLModel
from .registry import load_aggregator, load_model

#Csomagoló ostály a modellekhez, hogy a node könnyen kezelhesse a különböző modelleket, amiket a registryből betöltünk. A node csak ezt az osztályt használja, így a modellek implementációjától függetlenül működik.
class Aggregator_Wrapper:

    def __init__(self, aggregator_name: str, node_id: str) -> None:
        self.node_id = node_id
        self.aggregator: FLModel = load_aggregator(aggregator_name)

    def aggregate(self, weights_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        return self.aggregator.aggregate(weights_list)

    
