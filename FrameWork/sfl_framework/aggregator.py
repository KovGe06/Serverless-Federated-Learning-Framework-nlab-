from abc import ABC, abstractmethod
from typing import Any, Dict, List


class FLAggregator(ABC):

    @abstractmethod
    def aggregate(self, weights_list: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Súlyszótárak listájának aggregálása egyetlen globális modellé.

        Argumentum:
            weights_list: Az összes résztvevő klienstől származó súlyszótárak.

        Visszatérési érték:
            Egyetlen összevont súlyszótár.
        """
