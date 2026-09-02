import numpy as np
import pandas as pd

from goldbot.strategy import indicators as ind


def test_ema_tracks_a_flat_series():
    series = pd.Series([100.0] * 30)
    result = ind.ema(series, 10)
    assert np.isclose(result.iloc[-1], 100.0)


def test_rsi_is_bounded_0_100():
    prices = pd.Series(np.cumsum(np.random.default_rng(0).normal(0, 1, 200)) + 1000)
    result = ind.rsi(prices, 14)
    assert result.min() >= 0.0
    assert result.max() <= 100.0


def test_rsi_high_when_strictly_rising():
    prices = pd.Series(np.arange(1, 50, dtype=float))
    result = ind.rsi(prices, 14)
    assert result.iloc[-1] > 90.0


def test_atr_non_negative():
    df = pd.DataFrame(
        {
            "high": [10, 11, 12, 11, 13],
            "low": [9, 9.5, 10, 9, 11],
            "close": [9.5, 10.5, 11, 10, 12],
        }
    )
    result = ind.atr(df, 3)
    assert (result >= 0).all()
