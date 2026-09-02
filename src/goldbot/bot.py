"""Live/paper trading loop.

Polls the broker's price feed for new closed bars, runs the strategy on
the rolling window, and manages entries/exits through the same
`_check_exit` logic the backtester uses. Market data always comes from
MT5 (it's the only realistic source of live gold quotes here); the
*execution* side can be the paper broker (simulate fills, no real orders
-- use this to dry-run a config against live prices) or the real MT5
broker (places real orders -- use only after you've validated the
strategy in backtest and paper mode).
"""

from __future__ import annotations

import logging
import time

import pandas as pd

from goldbot.backtest.engine import _check_exit
from goldbot.broker.base import Broker, Side
from goldbot.config import BotConfig, mt5_credentials_from_env
from goldbot.risk.manager import RiskManager
from goldbot.strategy.base import Strategy

logger = logging.getLogger(__name__)

MT5_TIMEFRAME_MAP = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "M30": 30,
    "H1": 60,
}


def _fetch_latest_bars(symbol: str, timeframe: str, count: int) -> pd.DataFrame:
    import MetaTrader5 as mt5  # local import: only required for live mode

    tf_const = {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "M30": mt5.TIMEFRAME_M30,
        "H1": mt5.TIMEFRAME_H1,
    }[timeframe]

    rates = mt5.copy_rates_from_pos(symbol, tf_const, 0, count)
    if rates is None:
        raise RuntimeError(f"MT5 copy_rates_from_pos failed: {mt5.last_error()}")

    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.rename(columns={"tick_volume": "volume"})
    return df[["time", "open", "high", "low", "close", "volume"]]


class LiveBot:
    def __init__(self, config: BotConfig, strategy: Strategy, broker: Broker, window: int = 500):
        self.config = config
        self.strategy = strategy
        self.broker = broker
        self.risk = RiskManager(config.risk)
        self.window = window
        self._last_bar_time = None

    def _process_new_bar(self, bar: pd.Series, bar_index: int) -> None:
        current_date = bar["time"].date()
        equity = self.broker.get_equity(mark_price=bar["close"])
        self.risk.ensure_day(current_date, equity)

        for position in list(self.broker.get_open_positions()):
            hit, exit_price, reason = _check_exit(position, bar)
            if not hit and (bar_index - position.open_bar_index) >= self.config.strategy.max_holding_bars:
                hit, exit_price, reason = True, bar["close"], "time"
            if hit:
                pnl = self.broker.close_position(position, exit_price, bar["time"])
                self.risk.record_closed_trade_pnl(pnl)
                logger.info("Closed %s position: pnl=%.2f reason=%s", position.side.name, pnl, reason)

        signal = bar["signal"]
        equity = self.broker.get_equity(mark_price=bar["close"])
        open_count = len(self.broker.get_open_positions())
        if signal != 0 and self.risk.can_open_position(open_count, current_date, equity):
            side = Side.LONG if signal == 1 else Side.SHORT
            lots = self.risk.position_size_lots(equity, bar["sl_distance"])
            if lots > 0:
                self.broker.open_position(
                    side=side,
                    lots=lots,
                    price=bar["close"],
                    sl_distance=bar["sl_distance"],
                    tp_distance=bar["tp_distance"],
                    time=bar["time"],
                    bar_index=bar_index,
                )
                logger.info("Opened %s %.2f lots @ %.2f", side.name, lots, bar["close"])

        if self.risk.trading_halted():
            logger.warning("Daily loss limit reached, no new positions until tomorrow.")

    def run(self, poll_seconds: int = 5, max_iterations: int | None = None) -> None:
        strat_cfg = self.config.strategy
        iterations = 0
        while max_iterations is None or iterations < max_iterations:
            df = _fetch_latest_bars(strat_cfg.symbol, strat_cfg.timeframe, self.window)
            signals = self.strategy.generate_signals(df)

            # Only act once per newly *closed* bar (the last row from MT5's
            # copy_rates_from_pos with pos=0 is the still-forming bar, so we
            # act on the second-to-last row).
            closed = signals.iloc[-2]
            closed_index = len(signals) - 2

            if self._last_bar_time != closed["time"]:
                self._last_bar_time = closed["time"]
                self._process_new_bar(closed, closed_index)

            iterations += 1
            if max_iterations is None or iterations < max_iterations:
                time.sleep(poll_seconds)


def build_broker(config: BotConfig):
    if config.broker.kind == "paper":
        from goldbot.broker.paper import PaperBroker

        return PaperBroker(config.broker, contract_size=config.risk.contract_size)
    elif config.broker.kind == "mt5":
        from goldbot.broker.mt5_broker import MT5Broker

        return MT5Broker(
            config.broker,
            config.strategy.symbol,
            mt5_credentials_from_env(),
            expected_contract_size=config.risk.contract_size,
        )
    raise ValueError(f"Unknown broker kind: {config.broker.kind}")
