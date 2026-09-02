"""Configuration loading for goldbot.

Config is plain YAML so it can be edited without touching code. Secrets
(broker login/password/API keys) are read from environment variables,
never stored in the YAML file or in git.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import yaml


@dataclass
class StrategyConfig:
    symbol: str = "XAUUSD"
    timeframe: str = "M1"
    ema_fast: int = 8
    ema_slow: int = 21
    rsi_period: int = 14
    rsi_overbought: float = 75.0
    rsi_oversold: float = 25.0
    atr_period: int = 14
    atr_sl_multiple: float = 1.5
    atr_tp_multiple: float = 2.5
    max_holding_bars: int = 30


@dataclass
class RiskConfig:
    risk_per_trade_pct: float = 0.5
    max_daily_loss_pct: float = 3.0
    max_concurrent_positions: int = 1
    contract_size: float = 100.0  # oz per standard lot for XAUUSD
    min_lot: float = 0.01
    max_lot: float = 5.0
    lot_step: float = 0.01


@dataclass
class BrokerConfig:
    kind: str = "paper"  # "paper" or "mt5"
    starting_balance: float = 10_000.0
    point_size: float = 0.01  # smallest quoted price increment for XAUUSD
    spread_points: float = 20.0  # 20 points * 0.01 = $0.20 spread, typical for gold
    slippage_points: float = 5.0
    commission_per_lot: float = 0.0  # charged once per round-turn trade


@dataclass
class BotConfig:
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    broker: BrokerConfig = field(default_factory=BrokerConfig)
    log_level: str = "INFO"


def load_config(path: str | None) -> BotConfig:
    """Load a BotConfig from a YAML file, falling back to defaults for
    anything not present. `path=None` returns pure defaults."""
    if path is None:
        return BotConfig()

    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    return BotConfig(
        strategy=StrategyConfig(**raw.get("strategy", {})),
        risk=RiskConfig(**raw.get("risk", {})),
        broker=BrokerConfig(**raw.get("broker", {})),
        log_level=raw.get("log_level", "INFO"),
    )


def mt5_credentials_from_env() -> dict:
    """MT5 login credentials come from the environment only, never from
    a config file that might be committed to git."""
    return {
        "login": os.environ.get("MT5_LOGIN"),
        "password": os.environ.get("MT5_PASSWORD"),
        "server": os.environ.get("MT5_SERVER"),
    }
