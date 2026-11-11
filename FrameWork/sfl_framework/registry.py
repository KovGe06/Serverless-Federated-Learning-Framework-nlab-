import importlib


def load_model(name):
    module = importlib.import_module(f"sfl_framework.models.{name}")
    return module.Model()


def load_aggregator(name):
    module = importlib.import_module(f"sfl_framework.aggregators.{name}")
    return module.Aggregator()
