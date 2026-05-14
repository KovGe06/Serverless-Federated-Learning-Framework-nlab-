import importlib
from pathlib import Path
from typing import List

from .model import FLModel
from .aggregator import FLAggregator

PACKAGE_ROOT = Path(__file__).parent
MODELS_DIR = PACKAGE_ROOT / "models"
AGGREGATORS_DIR = PACKAGE_ROOT / "aggregators"


def available_models() -> List[str]:
    return [
        path.stem
        for path in MODELS_DIR.glob("*.py")
        if path.is_file() and path.name != "__init__.py"
    ]


def load_model(name: str) -> FLModel:
    module_name = f"sfl_framework.models.{name}"
    module = importlib.import_module(module_name)
    model_class = getattr(module, "Model", None)
    if model_class is None:
        raise ImportError(f"Model module {module_name} kötelező exportálni Model nevű osztályt.")
    model = model_class()
    if not isinstance(model, FLModel):
        raise TypeError(f"Model {module_name}.Muszáj az FLModelből öröklődnie.")
    return model


def available_aggregators() -> List[str]:
    return [
        path.stem
        for path in AGGREGATORS_DIR.glob("*.py")
        if path.is_file() and path.name != "__init__.py"
    ]


def load_aggregator(name: str) -> FLAggregator:
    module_name = f"sfl_framework.aggregators.{name}"
    module = importlib.import_module(module_name)
    agg_class = getattr(module, "Aggregator", None)
    if agg_class is None:
        raise ImportError(
            f"Aggregátor modul {module_name} kötelező exportálni Aggregator nevű osztályt."
        )
    agg = agg_class()
    if not isinstance(agg, FLAggregator):
        raise TypeError(
            f"Aggregátor {module_name}. Muszáj az FLAggregatorból öröklődnie."
        )
    return agg
 