from .registry import load_aggregator



#Csomagoló ostály a modellekhez, hogy a node könnyen kezelhesse a különböző modelleket, amiket a registryből betöltünk. A node csak ezt az osztályt használja, így a modellek implementációjától függetlenül működik.
class Aggregator_Wrapper:

    def __init__(self, aggregator_name, node_id):
        self.node_id = node_id
        self.aggregator = load_aggregator(aggregator_name)

    def aggregate(self, weights_list):
        return self.aggregator.aggregate(weights_list)
