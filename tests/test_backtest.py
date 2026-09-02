import numpy as np
import pandas as pd

from goldbot.backtest.engine import run_backtest
from goldbot.config import BotConfig, BrokerConfig, RiskConfig, StrategyConfig
from goldbot.strategy.scalping_ema_rsi import ScalpingEmaRsiStrategy


def _make_trending_df(n=300, seed=42):
    rng = np.random.default_rng(seed)
    steps = rng.normal(0.02, 0.3, n)  # slight upward drift + noise
    prices = 2000.0 + np.cumsum(steps)
    times = pd.date_range("2024-01-01", periods=n, freq="min")
    high = prices + np.abs(rng.normal(0.2, 0.1, n))
    low = prices - np.abs(rng.normal(0.2, 0.1, n))
    return pd.DataFrame(
        {
            "time": times,
            "open": prices,
            "high": high,
            "low": low,
            "close": prices,
            "volume": np.ones(n),
        }
    )


def _default_config():
    return BotConfig(
        strategy=StrategyConfig(ema_fast=3, ema_slow=8, rsi_period=5, atr_period=5, max_holding_bars=15),
        risk=RiskConfig(risk_per_trade_pct=0.5, max_daily_loss_pct=5.0, contract_size=100),
        broker=BrokerConfig(kind="paper", starting_balance=10_000, spread_points=20, slippage_points=5),
    )


def test_backtest_runs_end_to_end_and_produces_equity_curve():
    df = _make_trending_df()
    config = _default_config()
    strategy = ScalpingEmaRsiStrategy(config.strategy)

    result = run_backtest(df, strategy, config)

    assert len(result.equity_curve) == len(df)
    assert result.final_equity > 0
    assert 0.0 <= result.win_rate <= 1.0
    assert result.max_drawdown_pct >= 0.0


def test_backtest_closes_all_positions_by_end():
    df = _make_trending_df()
    config = _default_config()
    strategy = ScalpingEmaRsiStrategy(config.strategy)

    result = run_backtest(df, strategy, config)

    # final_equity should equal starting balance plus the sum of all trade pnl
    total_pnl = sum(t.pnl for t in result.trades)
    assert np.isclose(result.final_equity, config.broker.starting_balance + total_pnl)


def test_daily_loss_limit_stops_new_trades():
    df = _make_trending_df(n=500, seed=7)
    config = _default_config()
    config.risk.max_daily_loss_pct = 0.01  # trivially small, should halt almost immediately
    config.risk.risk_per_trade_pct = 5.0  # oversized risk to force a breach quickly
    strategy = ScalpingEmaRsiStrategy(config.strategy)

    result = run_backtest(df, strategy, config)
    # Should not blow through a huge number of trades once halted repeatedly same day.
    assert result.total_trades < len(df)
