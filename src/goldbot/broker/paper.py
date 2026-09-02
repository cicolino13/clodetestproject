"""Simulated broker: fills orders against a quoted price with spread and
slippage applied, and marks-to-market open positions for equity tracking.

Used for both backtesting (fed historical bars) and "paper" live trading
(fed a real-time price stream) so the exact same fill/PnL model is
exercised in both places.
"""

from __future__ import annotations

from datetime import datetime

from goldbot.broker.base import Broker, Position, Side
from goldbot.config import BrokerConfig


class PaperBroker(Broker):
    def __init__(self, config: BrokerConfig, contract_size: float):
        self.config = config
        self.contract_size = contract_size
        self.balance = config.starting_balance
        self._positions: dict[int, Position] = {}
        self._next_id = 1

    def _spread_offset(self) -> float:
        return self.config.spread_points * self.config.point_size / 2.0

    def _slippage_offset(self) -> float:
        return self.config.slippage_points * self.config.point_size

    def get_equity(self, mark_price: float | None = None) -> float:
        if mark_price is None or not self._positions:
            return self.balance
        unrealized = sum(self._unrealized_pnl(p, mark_price) for p in self._positions.values())
        return self.balance + unrealized

    def _unrealized_pnl(self, position: Position, mark_price: float) -> float:
        diff = mark_price - position.entry_price
        if position.side is Side.SHORT:
            diff = -diff
        return diff * position.lots * self.contract_size

    def get_open_positions(self) -> list[Position]:
        return list(self._positions.values())

    def open_position(
        self,
        side: Side,
        lots: float,
        price: float,
        sl_distance: float,
        tp_distance: float,
        time: datetime,
        bar_index: int,
    ) -> Position:
        offset = self._spread_offset() + self._slippage_offset()
        fill_price = price + offset if side is Side.LONG else price - offset

        if side is Side.LONG:
            sl_price = fill_price - sl_distance
            tp_price = fill_price + tp_distance
        else:
            sl_price = fill_price + sl_distance
            tp_price = fill_price - tp_distance

        position = Position(
            side=side,
            lots=lots,
            entry_price=fill_price,
            sl_price=sl_price,
            tp_price=tp_price,
            open_time=time,
            open_bar_index=bar_index,
            id=self._next_id,
        )
        self._next_id += 1
        self._positions[position.id] = position
        return position

    def close_position(self, position: Position, price: float, time: datetime) -> float:
        offset = self._spread_offset() + self._slippage_offset()
        fill_price = price - offset if position.side is Side.LONG else price + offset

        pnl = self._unrealized_pnl(position, fill_price)
        pnl -= self.config.commission_per_lot * position.lots

        self.balance += pnl
        self._positions.pop(position.id, None)
        return pnl
