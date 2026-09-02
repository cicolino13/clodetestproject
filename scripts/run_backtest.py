#!/usr/bin/env python3
"""Run a backtest of the scalping strategy over a historical CSV of
XAUUSD (or any single-symbol) OHLCV bars.

Usage:
    python scripts/run_backtest.py --data data/xauusd_m1.csv --config config/config.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from goldbot.backtest.engine import run_backtest
from goldbot.config import load_config
from goldbot.data.feed import load_csv
from goldbot.logging_setup import setup_logging
from goldbot.strategy.scalping_ema_rsi import ScalpingEmaRsiStrategy


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, help="Path to historical OHLCV CSV")
    parser.add_argument("--config", default=None, help="Path to config YAML (optional)")
    args = parser.parse_args()

    config = load_config(args.config)
    setup_logging(config.log_level)

    df = load_csv(args.data)
    strategy = ScalpingEmaRsiStrategy(config.strategy)

    result = run_backtest(df, strategy, config)

    print(result.summary())
    if result.trades:
        print("\nLast 10 trades:")
        for trade in result.trades[-10:]:
            print(
                f"  {trade.open_time} -> {trade.close_time} | {trade.side.name:5s} "
                f"{trade.lots} lots @ {trade.entry_price:.2f} -> {trade.exit_price:.2f} "
                f"| pnl={trade.pnl:.2f} ({trade.exit_reason})"
            )


if __name__ == "__main__":
    main()
