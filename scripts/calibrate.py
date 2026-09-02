#!/usr/bin/env python3
"""Grid-search the scalping strategy's parameters against historical
data and report the combinations that generalize best out-of-sample.

The data is split chronologically into a train and a test slice (no
shuffling -- this is a time series, and shuffling would leak future
information into training). Every candidate parameter set is backtested
on train; combinations that clear a minimum trade count and a maximum
drawdown are then re-ranked by their *test*-set performance, since a
config that only looks good in-sample is exactly what this script is
trying to avoid recommending.

This is a starting point for calibration, not a substitute for it: a
handful of days of one instrument is a small, single-regime sample, and
a config that wins here can still lose money in a different volatility
regime. Re-run this periodically against fresh data and treat the
output as a candidate to paper-trade, not a config to deploy blind.

Usage:
    python scripts/calibrate.py --data data/gc_1m.csv --out config/config.calibrated.yaml
"""

from __future__ import annotations

import argparse
import itertools
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import yaml

from goldbot.backtest.engine import run_backtest
from goldbot.config import BotConfig, BrokerConfig, RiskConfig, StrategyConfig
from goldbot.data.feed import load_csv
from goldbot.strategy.scalping_ema_rsi import ScalpingEmaRsiStrategy

PARAM_GRID = {
    "ema_fast": [5, 8, 13],
    "ema_slow": [21, 34],
    "rsi_thresholds": [(70, 30), (75, 25), (80, 20)],  # (overbought, oversold)
    "atr_sl_multiple": [1.0, 1.5, 2.0],
    "atr_tp_multiple": [1.5, 2.5, 3.0],
    "max_holding_bars": [15, 30],
}


def iter_candidates(base: StrategyConfig):
    keys = ["ema_fast", "ema_slow", "rsi_thresholds", "atr_sl_multiple", "atr_tp_multiple", "max_holding_bars"]
    for combo in itertools.product(*(PARAM_GRID[k] for k in keys)):
        ema_fast, ema_slow, (rsi_ob, rsi_os), atr_sl, atr_tp, max_hold = combo
        if ema_fast >= ema_slow:
            continue
        yield replace(
            base,
            ema_fast=ema_fast,
            ema_slow=ema_slow,
            rsi_overbought=rsi_ob,
            rsi_oversold=rsi_os,
            atr_sl_multiple=atr_sl,
            atr_tp_multiple=atr_tp,
            max_holding_bars=max_hold,
        )


def evaluate(df, strategy_config, risk_config, broker_config):
    strategy = ScalpingEmaRsiStrategy(strategy_config)
    config = BotConfig(strategy=strategy_config, risk=risk_config, broker=broker_config)
    return run_backtest(df, strategy, config)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True)
    parser.add_argument("--train-frac", type=float, default=0.7)
    parser.add_argument("--min-trades", type=int, default=15, help="Minimum train-set trades to consider a candidate")
    parser.add_argument("--max-drawdown-pct", type=float, default=25.0)
    parser.add_argument("--top-n", type=int, default=8, help="How many train survivors to re-rank on test")
    parser.add_argument("--out", default=None, help="Write the best candidate as a full config YAML here")
    args = parser.parse_args()

    df = load_csv(args.data)
    split = int(len(df) * args.train_frac)
    train_df, test_df = df.iloc[:split].reset_index(drop=True), df.iloc[split:].reset_index(drop=True)
    print(f"Loaded {len(df)} bars ({df['time'].iloc[0]} -> {df['time'].iloc[-1]})")
    print(f"Train: {len(train_df)} bars, Test: {len(test_df)} bars\n")

    base_strategy = StrategyConfig()
    risk_config = RiskConfig(risk_per_trade_pct=0.5, max_daily_loss_pct=3.0, contract_size=100)
    broker_config = BrokerConfig(starting_balance=10_000, spread_points=20, slippage_points=5)

    survivors = []
    for candidate in iter_candidates(base_strategy):
        train_result = evaluate(train_df, candidate, risk_config, broker_config)
        if train_result.total_trades < args.min_trades:
            continue
        if train_result.max_drawdown_pct > args.max_drawdown_pct:
            continue
        survivors.append((candidate, train_result))

    print(f"{len(survivors)} candidates cleared the train-set filters (min_trades>={args.min_trades}, "
          f"max_drawdown<={args.max_drawdown_pct}%)\n")

    survivors.sort(key=lambda pair: pair[1].profit_factor, reverse=True)
    shortlist = survivors[: args.top_n]

    ranked = []
    for candidate, train_result in shortlist:
        test_result = evaluate(test_df, candidate, risk_config, broker_config)
        ranked.append((candidate, train_result, test_result))

    ranked.sort(key=lambda triple: triple[2].profit_factor, reverse=True)

    print(f"{'ema':>7} {'rsi':>7} {'atr sl/tp':>10} {'hold':>5} | {'train pf':>8} {'train dd%':>9} {'trades':>6} "
          f"| {'test pf':>8} {'test dd%':>8} {'trades':>6}")
    for candidate, train_result, test_result in ranked:
        print(
            f"{candidate.ema_fast:>3}/{candidate.ema_slow:<3} "
            f"{candidate.rsi_oversold:>2.0f}/{candidate.rsi_overbought:<3.0f} "
            f"{candidate.atr_sl_multiple:>4.1f}/{candidate.atr_tp_multiple:<4.1f} "
            f"{candidate.max_holding_bars:>5} | "
            f"{train_result.profit_factor:>8.2f} {train_result.max_drawdown_pct:>9.2f} {train_result.total_trades:>6} | "
            f"{test_result.profit_factor:>8.2f} {test_result.max_drawdown_pct:>8.2f} {test_result.total_trades:>6}"
        )

    if not ranked:
        print("\nNo candidate cleared the filters -- try loosening --min-trades / --max-drawdown-pct, "
              "or the data sample may be too short/quiet to judge this strategy at all.")
        return

    best_candidate, best_train, best_test = ranked[0]
    print(f"\nBest out-of-sample candidate: ema {best_candidate.ema_fast}/{best_candidate.ema_slow}, "
          f"rsi {best_candidate.rsi_oversold:.0f}/{best_candidate.rsi_overbought:.0f}, "
          f"atr sl/tp {best_candidate.atr_sl_multiple}/{best_candidate.atr_tp_multiple}, "
          f"max_holding_bars {best_candidate.max_holding_bars}")
    print(f"  test: {best_test.summary()}")

    if args.out:
        out_config = {
            "log_level": "INFO",
            "strategy": {
                "symbol": base_strategy.symbol,
                "timeframe": base_strategy.timeframe,
                "ema_fast": best_candidate.ema_fast,
                "ema_slow": best_candidate.ema_slow,
                "rsi_period": best_candidate.rsi_period,
                "rsi_overbought": best_candidate.rsi_overbought,
                "rsi_oversold": best_candidate.rsi_oversold,
                "atr_period": best_candidate.atr_period,
                "atr_sl_multiple": best_candidate.atr_sl_multiple,
                "atr_tp_multiple": best_candidate.atr_tp_multiple,
                "max_holding_bars": best_candidate.max_holding_bars,
            },
            "risk": {
                "risk_per_trade_pct": risk_config.risk_per_trade_pct,
                "max_daily_loss_pct": risk_config.max_daily_loss_pct,
                "max_concurrent_positions": risk_config.max_concurrent_positions,
                "contract_size": risk_config.contract_size,
                "min_lot": risk_config.min_lot,
                "max_lot": risk_config.max_lot,
                "lot_step": risk_config.lot_step,
            },
            "broker": {
                "kind": "paper",
                "starting_balance": broker_config.starting_balance,
                "point_size": broker_config.point_size,
                "spread_points": broker_config.spread_points,
                "slippage_points": broker_config.slippage_points,
                "commission_per_lot": broker_config.commission_per_lot,
            },
        }
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(
                f"# Calibrated on {args.data} ({df['time'].iloc[0]} -> {df['time'].iloc[-1]}), "
                f"train/test split {args.train_frac:.0%}/{1 - args.train_frac:.0%}.\n"
                f"# Out-of-sample test result: {best_test.summary()}\n"
                f"# This is a small, single-regime sample -- paper-trade before trusting it.\n"
            )
            yaml.dump(out_config, fh, sort_keys=False)
        print(f"\nWrote calibrated config to {out_path}")


if __name__ == "__main__":
    main()
