#!/usr/bin/env python3
"""Validate an MT5 setup before pointing goldbot at it -- no orders are
placed. Checks: can we connect to the terminal, does the configured
symbol exist (and if not, what gold-like symbols does this broker
actually offer), and does the broker's contract size match what
risk.contract_size in your config assumes (a mismatch silently makes
every position size wrong).

Only works where the `MetaTrader5` package is installed, i.e. Windows
(or Wine) with an MT5 terminal. Run this first, before `run_live.py`.

Usage:
    python scripts/check_mt5_connection.py --config config/config.yaml
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from goldbot.config import load_config, mt5_credentials_from_env


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=None, help="Path to config YAML (optional, uses defaults otherwise)")
    args = parser.parse_args()

    try:
        import MetaTrader5 as mt5
    except ImportError:
        print(
            "The MetaTrader5 package is not installed in this Python "
            "environment. It only works on Windows (or Wine) with an MT5 "
            "terminal. Install it with: pip install MetaTrader5"
        )
        sys.exit(1)

    config = load_config(args.config)
    creds = mt5_credentials_from_env()

    init_kwargs = {}
    if creds.get("login"):
        init_kwargs["login"] = int(creds["login"])
    if creds.get("password"):
        init_kwargs["password"] = creds["password"]
    if creds.get("server"):
        init_kwargs["server"] = creds["server"]

    print("Connecting to MT5 terminal...")
    if not mt5.initialize(**init_kwargs):
        print(f"FAILED: mt5.initialize() -> {mt5.last_error()}")
        print(
            "Check that the MT5 terminal is installed and either already "
            "running/logged in, or that MT5_LOGIN/MT5_PASSWORD/MT5_SERVER "
            "are set correctly."
        )
        sys.exit(1)

    try:
        account = mt5.account_info()
        if account is None:
            print(f"FAILED: mt5.account_info() -> {mt5.last_error()}")
            sys.exit(1)

        print(f"OK: connected as account #{account.login} on {account.server}")
        print(f"  balance={account.balance:.2f} equity={account.equity:.2f} currency={account.currency}")
        print(f"  trade_allowed={account.trade_allowed} leverage=1:{account.leverage}")

        symbol = config.strategy.symbol
        print(f"\nLooking up configured symbol '{symbol}'...")
        info = mt5.symbol_info(symbol)

        if info is None:
            print(f"NOT FOUND: '{symbol}' doesn't exist on this broker.")
            print("Gold-like symbols this broker actually offers:")
            candidates = [s for s in mt5.symbols_get() if "XAU" in s.name.upper() or "GOLD" in s.name.upper()]
            if not candidates:
                print("  (none found -- check with your broker for the correct instrument name)")
            for s in candidates:
                print(f"  {s.name}")
            print(f"\nUpdate strategy.symbol in your config to the correct name and re-run this check.")
            sys.exit(1)

        if not info.visible:
            mt5.symbol_select(symbol, True)
            info = mt5.symbol_info(symbol)

        print(f"OK: '{symbol}' found (visible={info.visible})")
        print(f"  digits={info.digits} point={info.point} spread={info.spread} points")
        print(f"  volume: min={info.volume_min} max={info.volume_max} step={info.volume_step}")
        print(f"  trade_contract_size={info.trade_contract_size}")

        if info.trade_contract_size != config.risk.contract_size:
            print(
                f"  WARNING: config risk.contract_size ({config.risk.contract_size}) "
                f"!= broker's actual contract size ({info.trade_contract_size}). "
                "Position sizing will be wrong until you fix this in your config."
            )
        else:
            print("  risk.contract_size in config matches the broker. Good.")

        filling_names = []
        if info.filling_mode & mt5.SYMBOL_FILLING_FOK:
            filling_names.append("FOK")
        if info.filling_mode & mt5.SYMBOL_FILLING_IOC:
            filling_names.append("IOC")
        print(f"  supported filling modes: {filling_names or ['RETURN only']}")

        tick = mt5.symbol_info_tick(symbol)
        if tick is not None:
            print(f"  latest tick: bid={tick.bid} ask={tick.ask} spread=${tick.ask - tick.bid:.2f}")

        print("\nAll checks passed. No orders were placed.")

    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
