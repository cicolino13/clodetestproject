"""Live broker adapter for MetaTrader 5.

This requires the `MetaTrader5` Python package and a running MT5
terminal, which only exists on Windows (or under Wine). The import is
therefore optional: everything else in goldbot (backtesting, the paper
broker, strategy/risk logic) works without it installed.

This adapter is intentionally minimal and un-battle-tested — treat it as
a starting point, run it against a demo account first, and only point it
at a live account once you've verified fills/PnL match your expectations
in your own logs. Never hardcode credentials here; they are read from
environment variables via `goldbot.config.mt5_credentials_from_env`.

Before wiring this into `run_live.py`, run `scripts/check_mt5_connection.py`
-- it validates the terminal connection, the exact broker symbol name
(often not a bare "XAUUSD", e.g. "XAUUSD.m" or "GOLD#"), and the
contract size goldbot's risk sizing assumes, without placing any orders.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime

from goldbot.broker.base import Broker, Position, Side
from goldbot.config import BrokerConfig

logger = logging.getLogger(__name__)

try:
    import MetaTrader5 as mt5  # type: ignore
except ImportError:  # pragma: no cover - exercised only where MT5 is installed
    mt5 = None


def pick_filling_type(mt5_module, filling_mode: int) -> int:
    """MT5 rejects an order whose `type_filling` isn't one the symbol/broker
    supports (retcode 10030, "Unsupported filling mode"). `filling_mode` is
    the bitmask from `symbol_info.filling_mode`; pick the first mode the
    symbol actually advertises, falling back to RETURN, which is the most
    broadly accepted mode for symbols that don't advertise FOK/IOC.
    """
    if filling_mode & mt5_module.SYMBOL_FILLING_FOK:
        return mt5_module.ORDER_FILLING_FOK
    if filling_mode & mt5_module.SYMBOL_FILLING_IOC:
        return mt5_module.ORDER_FILLING_IOC
    return mt5_module.ORDER_FILLING_RETURN


def normalize_volume(volume_min: float, volume_max: float, volume_step: float, lots: float) -> float:
    """Round `lots` down to the broker's volume step and clamp to its
    min/max -- a size that doesn't line up with the step is rejected
    outright (retcode 10014, "Invalid volume")."""
    if volume_step <= 0:
        return lots
    steps = round(lots / volume_step)
    normalized = steps * volume_step
    normalized = max(volume_min, min(volume_max, normalized))
    return round(normalized, 8)


class MT5Broker(Broker):
    def __init__(self, config: BrokerConfig, symbol: str, credentials: dict, expected_contract_size: float | None = None):
        if mt5 is None:
            raise RuntimeError(
                "The MetaTrader5 package is not installed. It only works on "
                "Windows with an MT5 terminal. Install it with "
                "`pip install MetaTrader5` on a supported platform, or use "
                "broker.kind='paper' for backtesting/paper trading."
            )

        self.config = config
        self.symbol = symbol

        init_kwargs = {}
        terminal_path = os.environ.get("MT5_TERMINAL_PATH")
        if terminal_path:
            init_kwargs["path"] = terminal_path
        if credentials.get("login"):
            init_kwargs["login"] = int(credentials["login"])
        if credentials.get("password"):
            init_kwargs["password"] = credentials["password"]
        if credentials.get("server"):
            init_kwargs["server"] = credentials["server"]

        if not mt5.initialize(**init_kwargs):
            raise RuntimeError(
                f"MT5 initialize() failed: {mt5.last_error()}. Make sure the MT5 "
                "terminal is installed/running (or set MT5_TERMINAL_PATH), and "
                "that MT5_LOGIN/MT5_PASSWORD/MT5_SERVER are correct if you're "
                "not already logged in inside the terminal."
            )

        if not mt5.symbol_select(self.symbol, True):
            raise RuntimeError(
                f"MT5 could not select symbol '{self.symbol}'. Your broker may "
                "use a different name (e.g. 'XAUUSD.m', 'GOLD#') -- run "
                "scripts/check_mt5_connection.py to list candidates."
            )

        info = mt5.symbol_info(self.symbol)
        if info is None:
            raise RuntimeError(f"MT5 symbol_info() returned nothing for '{self.symbol}'")

        if expected_contract_size and info.trade_contract_size != expected_contract_size:
            logger.warning(
                "risk.contract_size in config (%s) doesn't match this broker's "
                "actual contract size for %s (%s). Position sizing will be off "
                "by that ratio -- update risk.contract_size to match.",
                expected_contract_size,
                self.symbol,
                info.trade_contract_size,
            )

        self._filling_type = pick_filling_type(mt5, info.filling_mode)
        self._volume_min = info.volume_min
        self._volume_max = info.volume_max
        self._volume_step = info.volume_step
        self._digits = info.digits

    def _round_price(self, price: float) -> float:
        return round(price, self._digits)

    def get_equity(self, mark_price: float | None = None) -> float:
        info = mt5.account_info()
        if info is None:
            raise RuntimeError(f"MT5 account_info() failed: {mt5.last_error()}")
        return float(info.equity)

    def get_open_positions(self) -> list[Position]:
        raw = mt5.positions_get(symbol=self.symbol) or []
        result = []
        for p in raw:
            side = Side.LONG if p.type == mt5.ORDER_TYPE_BUY else Side.SHORT
            result.append(
                Position(
                    side=side,
                    lots=p.volume,
                    entry_price=p.price_open,
                    sl_price=p.sl,
                    tp_price=p.tp,
                    open_time=datetime.fromtimestamp(p.time),
                    open_bar_index=-1,
                    id=p.ticket,
                )
            )
        return result

    def open_position(
        self,
        side: Side,
        lots: float,
        price: float,
        sl_distance: float,
        tp_distance: float,
        time: datetime,
        bar_index: int,
    ) -> Position:
        tick = mt5.symbol_info_tick(self.symbol)
        if tick is None:
            raise RuntimeError(f"MT5 symbol_info_tick failed for {self.symbol}")

        lots = normalize_volume(self._volume_min, self._volume_max, self._volume_step, lots)
        if lots <= 0:
            raise RuntimeError(f"Normalized volume is 0 for requested lots (broker min={self._volume_min})")

        order_type = mt5.ORDER_TYPE_BUY if side is Side.LONG else mt5.ORDER_TYPE_SELL
        entry_price = tick.ask if side is Side.LONG else tick.bid
        sl_price = entry_price - sl_distance if side is Side.LONG else entry_price + sl_distance
        tp_price = entry_price + tp_distance if side is Side.LONG else entry_price - tp_distance

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": lots,
            "type": order_type,
            "price": self._round_price(entry_price),
            "sl": self._round_price(sl_price),
            "tp": self._round_price(tp_price),
            "deviation": 10,
            "magic": 20240101,
            "comment": "goldbot",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_type,
        }
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"MT5 order_send failed: {result}")

        logger.info("Opened %s %s lots @ %s (ticket=%s)", side.name, lots, entry_price, result.order)

        return Position(
            side=side,
            lots=lots,
            entry_price=entry_price,
            sl_price=sl_price,
            tp_price=tp_price,
            open_time=time,
            open_bar_index=bar_index,
            id=result.order,
        )

    def close_position(self, position: Position, price: float, time: datetime) -> float:
        tick = mt5.symbol_info_tick(self.symbol)
        close_type = mt5.ORDER_TYPE_SELL if position.side is Side.LONG else mt5.ORDER_TYPE_BUY
        close_price = tick.bid if position.side is Side.LONG else tick.ask

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": position.lots,
            "type": close_type,
            "position": position.id,
            "price": self._round_price(close_price),
            "deviation": 10,
            "magic": 20240101,
            "comment": "goldbot-close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_type,
        }
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"MT5 close order_send failed: {result}")

        diff = close_price - position.entry_price
        if position.side is Side.SHORT:
            diff = -diff
        pnl = diff * position.lots * 100.0  # approximate; MT5's own history/account_info is authoritative
        logger.info("Closed position %s @ %s (approx pnl=%.2f)", position.id, close_price, pnl)
        return pnl
