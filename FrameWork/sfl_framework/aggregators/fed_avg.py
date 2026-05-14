# FedAvg aggregation: uniform averaging of weights across all clients.
#
# Based on: McMahan et al., "Communication-Efficient Learning of Deep Networks
# from Decentralized Data", AISTATS 2017 (https://arxiv.org/abs/1602.05629)
#
# The generic multi-key iteration approach (supporting arbitrary model shapes)
# is inspired by FedLess (https://github.com/Serverless-Federated-Learning/FedLess),
# which iterates over weight arrays by index to handle any model architecture.
import numpy as np
from typing import Any, Dict, List

from ..aggregator import FLAggregator


class Aggregator(FLAggregator):
    def aggregate(self, weights_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not weights_list:
            return {}

        result: Dict[str, Any] = {}
        n = len(weights_list)

        for key in weights_list[0]:
            #minden ami nem kezdődik _-vel, az adat
            if key.startswith("_"):
                continue

            values = [w[key] for w in weights_list]
            first_value = values[0]

            if isinstance(first_value, np.ndarray):
                result[key] = np.mean(values, axis=0)
            elif isinstance(first_value, list):
                result[key] = np.mean(np.array(values, dtype=float), axis=0).tolist()
            else:
                result[key] = sum(values) / n

        return result
