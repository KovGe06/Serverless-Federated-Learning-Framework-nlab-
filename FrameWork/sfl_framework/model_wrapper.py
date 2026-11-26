from .registry import load_model

#Csomagoló ostály a modellekhez, hogy a node könnyen kezelhesse a különböző modelleket, amiket a registryből betöltünk. A node csak ezt az osztályt használja, így a modellek implementációjától függetlenül működik.
class Model_Wrapper:

    def __init__(self, model_name, node_id):
        self.node_id = node_id
        self.model = load_model(model_name)
        self.model.initialize()

    def train(self, payload):
        self.model.train(payload)

    def evaluate(self, payload):
        return self.model.evaluate(payload)

    def predict(self, payload):
        return self.model.predict(payload)

    def get_weights(self):
        return self.model.get_weights()

    def set_weights(self, weights):
        self.model.set_weights(weights)
