class FLModel:

    def __init__(self):
        self.weights = {}

    def initialize(self):
        raise NotImplementedError

    def train(self, payload):
        raise NotImplementedError

    def evaluate(self, payload):
        raise NotImplementedError

    def predict(self, payload):
        raise NotImplementedError

    def get_weights(self):
        return self.weights

    def set_weights(self, weights):
        self.weights = weights
