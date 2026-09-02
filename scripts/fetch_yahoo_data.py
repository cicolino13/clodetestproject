#!/usr/bin/env python3
"""Fetch historical OHLCV bars from Yahoo Finance's public chart API and
write them out in the CSV schema goldbot expects (time,open,high,low,
close,volume).

There's no continuous, key-free spot XAUUSD feed available here, so this
defaults to COMEX Gold futures (`GC=F`), which trade almost 24/5 and
track spot gold closely enough for strategy calibration -- expect a
small, roughly constant basis versus a broker's actual XAUUSD quotes,
not a source of exploitable "edge" in a backtest.

Yahoo enforces short lookback windows for fine granularity (roughly 8
days for 1m bars, 60 days for 5m bars); ask for more than that and it
silently returns what it has.

Usage:
    python scripts/fetch_yahoo_data.py --symbol GC=F --range 8d --interval 1m --out data/gc_1m.csv
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

import pandas as pd

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_}&interval={interval}"


def fetch(symbol: str, range_: str, interval: str) -> pd.DataFrame:
    url = CHART_URL.format(symbol=symbol, range_=range_, interval=interval)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)

    result = payload.get("chart", {}).get("result")
    if not result:
        error = payload.get("chart", {}).get("error")
        raise RuntimeError(f"Yahoo chart API returned no data for {symbol}: {error}")

    result = result[0]
    timestamps = result["timestamp"]
    quote = result["indicators"]["quote"][0]

    df = pd.DataFrame(
        {
            "time": pd.to_datetime(timestamps, unit="s", utc=True),
            "open": quote["open"],
            "high": quote["high"],
            "low": quote["low"],
            "close": quote["close"],
            "volume": quote["volume"],
        }
    )
    # Yahoo pads gaps (session close, holidays) with nulls -- drop them.
    df = df.dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True)
    df["volume"] = df["volume"].fillna(0)
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", default="GC=F", help="Yahoo ticker (default: GC=F, COMEX Gold futures)")
    parser.add_argument("--range", dest="range_", default="8d", help="e.g. 5d, 8d, 60d, 1y")
    parser.add_argument("--interval", default="1m", help="e.g. 1m, 5m, 15m, 1h, 1d")
    parser.add_argument("--out", required=True, help="Output CSV path")
    args = parser.parse_args()

    df = fetch(args.symbol, args.range_, args.interval)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(df)} bars ({df['time'].iloc[0]} -> {df['time'].iloc[-1]}) to {out_path}")


if __name__ == "__main__":
    main()
