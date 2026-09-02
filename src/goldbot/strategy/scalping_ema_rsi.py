"""EMA crossover + RSI filter scalping strategy for XAU/USD.

Rationale (short timeframes, e.g. M1/M5):
- A fast/slow EMA crossover catches short-lived momentum bursts, which is
  what a scalper is trying to ride.
- The RSI filter avoids buying into an already-overbought spike or
  shorting into an already-oversold flush, both very common on gold
  during news spikes and both a frequent source of scalping losses.
- ATR sizes the stop-loss/take-profit to current volatility instead of a
  fixed pip value, so the same strategy behaves sanely both in quiet
  Asian-session ranges and during volatile London/NY overlap.
"""

from __future__ import annotations

import pandas as pd

from goldbot.config import StrategyConfig
from goldbot.strategy import indicators as ind
from goldbot.strategy.base import Strategy


class ScalpingEmaRsiStrategy(Strategy):
    def __init__(self, config: StrategyConfig):
        self.config = config

    def generate_signals(self, df: pd.DataFrame) -> pd.DataFrame:
        cfg = self.config
        out = df.copy()

        out["ema_fast"] = ind.ema(out["close"], cfg.ema_fast)
        out["ema_slow"] = ind.ema(out["close"], cfg.ema_slow)
        out["rsi"] = ind.rsi(out["close"], cfg.rsi_period)
        out["atr"] = ind.atr(out, cfg.atr_period)

        fast_above_slow = out["ema_fast"] > out["ema_slow"]
        crossover_up = fast_above_slow & ~fast_above_slow.shift(1).fillna(False)
        crossover_down = ~fast_above_slow & fast_above_slow.shift(1).fillna(True)

        long_entry = crossover_up & (out["rsi"] < cfg.rsi_overbought)
        short_entry = crossover_down & (out["rsi"] > cfg.rsi_oversold)

        out["signal"] = 0
        out.loc[long_entry, "signal"] = 1
        out.loc[short_entry, "signal"] = -1

        out["sl_distance"] = out["atr"] * cfg.atr_sl_multiple
        out["tp_distance"] = out["atr"] * cfg.atr_tp_multiple

        # Indicators need a warm-up period; don't trade before they've
        # stabilized.
        warmup = max(cfg.ema_slow, cfg.rsi_period, cfg.atr_period)
        out.loc[out.index[:warmup], "signal"] = 0

        return out
