import numpy as np

from ..aggregator import FLAggregator


class Aggregator(FLAggregator):
    def aggregate(self, weights_list):
        result = {}
        for key in weights_list[0]:
            if key.startswith("_"):
                continue
            values = np.array([w[key] for w in weights_list])
            result[key] = np.median(values, axis=0).tolist()
        return result
