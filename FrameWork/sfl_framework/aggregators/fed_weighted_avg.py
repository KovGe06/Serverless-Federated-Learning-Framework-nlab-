import numpy as np

from ..aggregator import FLAggregator


class Aggregator(FLAggregator):
    def aggregate(self, weights_list):
        counts = [w.get("_data_count", 1) for w in weights_list]

        result = {}
        for key in weights_list[0]:
            if key.startswith("_"):
                continue
            values = np.array([w[key] for w in weights_list])
            result[key] = np.average(values, axis=0, weights=counts).tolist()
        result["_data_count"] = sum(counts)
        return result
