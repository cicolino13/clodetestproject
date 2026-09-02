from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Side(Enum):
    LONG = 1
    SHORT = -1


@dataclass
class Position:
    side: Side
    lots: float
    entry_price: float
    sl_price: float
    tp_price: float
    open_time: datetime
    open_bar_index: int
    id: int


class Broker(ABC):
    """Common interface for anything that can execute orders: a
    historical simulation, a live paper account, or a real broker."""

    @abstractmethod
    def get_equity(self) -> float: ...

    @abstractmethod
    def get_open_positions(self) -> list[Position]: ...

    @abstractmethod
    def open_position(
        self,
        side: Side,
        lots: float,
        price: float,
        sl_distance: float,
        tp_distance: float,
        time: datetime,
        bar_index: int,
    ) -> Position: ...

    @abstractmethod
    def close_position(self, position: Position, price: float, time: datetime) -> float:
        """Close a position at `price`, returning realized pnl."""
        ...
