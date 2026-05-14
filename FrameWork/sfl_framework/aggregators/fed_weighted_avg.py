"""Data-size weighted federated averaging.

Each client's contribution is weighted proportionally to the number of local
training samples it used, as indicated by the ``_data_count`` key in its
weight dictionary.  Falls back to uniform averaging (FedAvg) when
``_data_count`` is absent or zero in all submissions.

Reference: McMahan et al., "Communication-Efficient Learning of Deep Networks
from Decentralized Data", AISTATS 2017 — Section 3 (weighted variant).
"""
from typing import Any, Dict, List

from ..aggregator import FLAggregator


class Aggregator(FLAggregator):
    def aggregate(self, weights_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not weights_list:
            return {}

        counts = [float(w.get("_data_count", 0)) for w in weights_list]
        total = sum(counts)

        if total <= 0:
            n = len(weights_list)
            counts = [1.0] * n
            total = float(n)

        result: Dict[str, Any] = {}

        for key in weights_list[0]:
            #minden ami nem kezdődik _-vel, az adat
            if key.startswith("_"):
                continue

            values = [w[key] for w in weights_list if key in w]
            ws = counts[: len(values)]
            ws_total = sum(ws) or 1.0
            first = values[0]

            if isinstance(first, list):
                n_elem = len(first)
                result[key] = [
                    sum(ws[i] * float(v[j]) for i, v in enumerate(values) if j < len(v)) / ws_total
                    for j in range(n_elem)
                ]
            else:
                result[key] = sum(ws[i] * float(v) for i, v in enumerate(values)) / ws_total

        return result
