#!/usr/bin/env python3
"""Run the bot against live MT5 market data.

Broker execution mode is controlled by `broker.kind` in the config:
  - "paper": simulate fills against live quotes, no real orders (default
    and strongly recommended until you trust the strategy's results).
  - "mt5": places real orders through the MetaTrader 5 terminal. Requires
    MT5_LOGIN / MT5_PASSWORD / MT5_SERVER environment variables.

Usage:
    python scripts/run_live.py --config config/config.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from goldbot.bot import LiveBot, build_broker
from goldbot.config import load_config
from goldbot.logging_setup import setup_logging
from goldbot.strategy.scalping_ema_rsi import ScalpingEmaRsiStrategy


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="Path to config YAML")
    parser.add_argument("--poll-seconds", type=int, default=5)
    args = parser.parse_args()

    config = load_config(args.config)
    setup_logging(config.log_level)

    if config.broker.kind == "mt5":
        print(
            "WARNING: broker.kind is 'mt5' -- this will place REAL orders. "
            "Make sure you have backtested and paper-traded this config first."
        )

    strategy = ScalpingEmaRsiStrategy(config.strategy)
    broker = build_broker(config)
    bot = LiveBot(config, strategy, broker)
    bot.run(poll_seconds=args.poll_seconds)


if __name__ == "__main__":
    main()
