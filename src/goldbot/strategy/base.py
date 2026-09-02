from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class Strategy(ABC):
    """A strategy turns an OHLCV DataFrame into a DataFrame with an added
    `signal` column (1 = long, -1 = short, 0 = flat) plus `sl_distance`
    and `tp_distance` columns (in price units) used for position sizing
    and stop/target placement at the moment a signal fires.
    """

    @abstractmethod
    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        raise NotImplementedError
