"""Coordinate-wise median aggregation (robust to outlier clients).

Unlike FedAvg, this aggregator computes the element-wise median of weights,
which is resistant to Byzantine clients sending poisoned updates.

Reference: Yin et al., "Byzantine-Robust Distributed Learning: Towards Optimal
Statistical Rates", ICML 2018.
"""
from typing import Any, Dict, List

from ..aggregator import FLAggregator


def _median(values: List[float]) -> float:
    s = sorted(values)
    n = len(s)
    mid = n // 2
    return s[mid] if n % 2 == 1 else (s[mid - 1] + s[mid]) / 2.0


class Aggregator(FLAggregator):
    def aggregate(self, weights_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not weights_list:
            return {}

        result: Dict[str, Any] = {}

        for key in weights_list[0]:
            #minden ami nem kezdődik _-vel, az adat
            if key.startswith("_"):
                continue 

            values = [w[key] for w in weights_list if key in w]
            first = values[0]

            if isinstance(first, list):
                n_elem = len(first)
                result[key] = [
                    _median([float(v[i]) for v in values if i < len(v)])
                    for i in range(n_elem)
                ]
            else:
                result[key] = _median([float(v) for v in values])

        return result
