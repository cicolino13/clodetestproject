"""Position sizing and account-level risk controls.

Scalping means many trades per session, which also means many chances to
compound a bad day into a blown account. This module is deliberately the
one place that decides "are we allowed to take this trade at all" — the
strategy only ever proposes signals, it never sizes or gates them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from goldbot.config import RiskConfig


@dataclass
class RiskManager:
    config: RiskConfig
    _day: date | None = field(default=None, init=False, repr=False)
    _day_start_equity: float = field(default=0.0, init=False, repr=False)
    _day_realized_pnl: float = field(default=0.0, init=False, repr=False)
    _halted_today: bool = field(default=False, init=False, repr=False)

    def start_of_day(self, current_date: date, equity: float) -> None:
        self._day = current_date
        self._day_start_equity = equity
        self._day_realized_pnl = 0.0
        self._halted_today = False

    def _ensure_day(self, current_date: date, equity: float) -> None:
        if self._day != current_date:
            self.start_of_day(current_date, equity)

    def ensure_day(self, current_date: date, equity: float) -> None:
        """Public wrapper: rolls over daily-loss tracking if `current_date`
        is a new trading day. Safe to call on every bar/tick."""
        self._ensure_day(current_date, equity)

    def record_closed_trade_pnl(self, pnl: float) -> None:
        self._day_realized_pnl += pnl
        max_loss = self._day_start_equity * (self.config.max_daily_loss_pct / 100.0)
        if self._day_start_equity > 0 and -self._day_realized_pnl >= max_loss > 0:
            self._halted_today = True

    def trading_halted(self) -> bool:
        return self._halted_today

    def can_open_position(self, open_positions_count: int, current_date: date, equity: float) -> bool:
        self._ensure_day(current_date, equity)
        if self._halted_today:
            return False
        return open_positions_count < self.config.max_concurrent_positions

    def position_size_lots(self, equity: float, sl_distance_price: float) -> float:
        """Risk `risk_per_trade_pct` of equity, sized against the
        stop-loss distance for this trade."""
        if sl_distance_price <= 0 or equity <= 0:
            return 0.0

        risk_amount = equity * (self.config.risk_per_trade_pct / 100.0)
        raw_lots = risk_amount / (sl_distance_price * self.config.contract_size)

        step = self.config.lot_step
        lots = math.floor(raw_lots / step) * step
        lots = max(self.config.min_lot, min(self.config.max_lot, lots))
        return round(lots, 2)
