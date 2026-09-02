"""Bar-by-bar backtest engine.

Fills are simulated one bar at a time: a signal on bar i opens a position
at bar i's close (via the paper broker, which applies spread/slippage),
and each subsequent bar's high/low is checked against the position's
stop-loss/take-profit before the next signal is considered. This is a
simplification (a real tick-by-tick fill could hit SL and TP within the
same bar in either order) but is standard for indicator-driven backtests
and is conservative enough for judging a scalping strategy's edge.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from goldbot.broker.base import Position, Side
from goldbot.broker.paper import PaperBroker
from goldbot.config import BotConfig
from goldbot.risk.manager import RiskManager
from goldbot.strategy.base import Strategy


@dataclass
class Trade:
    side: Side
    lots: float
    entry_price: float
    exit_price: float
    open_time: object
    close_time: object
    pnl: float
    exit_reason: str


@dataclass
class BacktestResult:
    trades: list[Trade] = field(default_factory=list)
    equity_curve: list[float] = field(default_factory=list)
    final_equity: float = 0.0

    @property
    def total_trades(self) -> int:
        return len(self.trades)

    @property
    def win_rate(self) -> float:
        if not self.trades:
            return 0.0
        wins = sum(1 for t in self.trades if t.pnl > 0)
        return wins / len(self.trades)

    @property
    def profit_factor(self) -> float:
        gross_profit = sum(t.pnl for t in self.trades if t.pnl > 0)
        gross_loss = -sum(t.pnl for t in self.trades if t.pnl < 0)
        if gross_loss == 0:
            return float("inf") if gross_profit > 0 else 0.0
        return gross_profit / gross_loss

    @property
    def max_drawdown_pct(self) -> float:
        if not self.equity_curve:
            return 0.0
        peak = self.equity_curve[0]
        max_dd = 0.0
        for equity in self.equity_curve:
            peak = max(peak, equity)
            dd = (peak - equity) / peak if peak > 0 else 0.0
            max_dd = max(max_dd, dd)
        return max_dd * 100.0

    def summary(self) -> str:
        return (
            f"Trades: {self.total_trades} | Win rate: {self.win_rate:.1%} | "
            f"Profit factor: {self.profit_factor:.2f} | "
            f"Max drawdown: {self.max_drawdown_pct:.2f}% | "
            f"Final equity: {self.final_equity:.2f}"
        )


def _check_exit(position: Position, bar: pd.Series) -> tuple[bool, float, str]:
    if position.side is Side.LONG:
        hit_sl = bar["low"] <= position.sl_price
        hit_tp = bar["high"] >= position.tp_price
        # Conservative assumption when both are touched in the same bar.
        if hit_sl and hit_tp:
            return True, position.sl_price, "sl"
        if hit_sl:
            return True, position.sl_price, "sl"
        if hit_tp:
            return True, position.tp_price, "tp"
    else:
        hit_sl = bar["high"] >= position.sl_price
        hit_tp = bar["low"] <= position.tp_price
        if hit_sl and hit_tp:
            return True, position.sl_price, "sl"
        if hit_sl:
            return True, position.sl_price, "sl"
        if hit_tp:
            return True, position.tp_price, "tp"
    return False, 0.0, ""


def run_backtest(df: pd.DataFrame, strategy: Strategy, config: BotConfig) -> BacktestResult:
    signals = strategy.generate_signals(df)
    broker = PaperBroker(config.broker, contract_size=config.risk.contract_size)
    risk = RiskManager(config.risk)

    result = BacktestResult()
    max_holding = config.strategy.max_holding_bars

    for i, bar in signals.iterrows():
        current_date = bar["time"].date()
        equity = broker.get_equity(mark_price=bar["close"])
        risk.ensure_day(current_date, equity)

        # 1. Manage open positions: SL/TP first, then max-holding-bars exit.
        for position in list(broker.get_open_positions()):
            hit, exit_price, reason = _check_exit(position, bar)
            if not hit and (i - position.open_bar_index) >= max_holding:
                hit, exit_price, reason = True, bar["close"], "time"

            if hit:
                pnl = broker.close_position(position, exit_price, bar["time"])
                risk.record_closed_trade_pnl(pnl)
                result.trades.append(
                    Trade(
                        side=position.side,
                        lots=position.lots,
                        entry_price=position.entry_price,
                        exit_price=exit_price,
                        open_time=position.open_time,
                        close_time=bar["time"],
                        pnl=pnl,
                        exit_reason=reason,
                    )
                )

        # 2. Consider a new entry.
        signal = bar["signal"]
        equity = broker.get_equity(mark_price=bar["close"])
        if signal != 0 and risk.can_open_position(len(broker.get_open_positions()), current_date, equity):
            side = Side.LONG if signal == 1 else Side.SHORT
            lots = risk.position_size_lots(equity, bar["sl_distance"])
            if lots > 0:
                broker.open_position(
                    side=side,
                    lots=lots,
                    price=bar["close"],
                    sl_distance=bar["sl_distance"],
                    tp_distance=bar["tp_distance"],
                    time=bar["time"],
                    bar_index=i,
                )

        result.equity_curve.append(broker.get_equity(mark_price=bar["close"]))

    # Close anything still open at the end of the backtest at the last price.
    last_bar = signals.iloc[-1]
    for position in list(broker.get_open_positions()):
        pnl = broker.close_position(position, last_bar["close"], last_bar["time"])
        result.trades.append(
            Trade(
                side=position.side,
                lots=position.lots,
                entry_price=position.entry_price,
                exit_price=last_bar["close"],
                open_time=position.open_time,
                close_time=last_bar["time"],
                pnl=pnl,
                exit_reason="end_of_data",
            )
        )

    result.final_equity = broker.get_equity()
    return result
