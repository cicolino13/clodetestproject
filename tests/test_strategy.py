import numpy as np
import pandas as pd

from goldbot.config import StrategyConfig
from goldbot.strategy.scalping_ema_rsi import ScalpingEmaRsiStrategy


def _make_df(prices):
    n = len(prices)
    times = pd.date_range("2024-01-01", periods=n, freq="min")
    prices = np.asarray(prices, dtype=float)
    return pd.DataFrame(
        {
            "time": times,
            "open": prices,
            "high": prices + 0.1,
            "low": prices - 0.1,
            "close": prices,
            "volume": np.ones(n),
        }
    )


def test_no_signals_on_flat_market():
    df = _make_df([2000.0] * 60)
    strategy = ScalpingEmaRsiStrategy(StrategyConfig(ema_fast=3, ema_slow=8, rsi_period=5, atr_period=5))
    signals = strategy.generate_signals(df)
    assert (signals["signal"] == 0).all()


def _noisy_uptrend_prices():
    rng = np.random.default_rng(1)
    # Noisy chop for the warm-up period keeps RSI away from the extremes,
    # then a gentle, slightly noisy drift up gives the EMA crossover a
    # chance to fire before RSI saturates near 100.
    chop = 2000.0 + rng.normal(0, 0.15, 30)
    drift = 2000.0 + np.cumsum(rng.normal(0.15, 0.2, 60))
    return list(chop) + list(drift)


def test_long_signal_fires_on_sustained_uptrend():
    df = _make_df(_noisy_uptrend_prices())
    strategy = ScalpingEmaRsiStrategy(
        StrategyConfig(ema_fast=3, ema_slow=8, rsi_period=5, rsi_overbought=90, atr_period=5)
    )
    signals = strategy.generate_signals(df)
    assert (signals["signal"] == 1).any()


def test_sl_tp_distances_are_positive_when_signal_fires():
    df = _make_df(_noisy_uptrend_prices())
    strategy = ScalpingEmaRsiStrategy(
        StrategyConfig(ema_fast=3, ema_slow=8, rsi_period=5, rsi_overbought=90, atr_period=5)
    )
    signals = strategy.generate_signals(df)
    fired = signals[signals["signal"] != 0]
    assert len(fired) > 0
    assert (fired["sl_distance"] > 0).all()
    assert (fired["tp_distance"] > 0).all()
