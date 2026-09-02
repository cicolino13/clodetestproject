"""Live broker adapter for MetaTrader 5.

This requires the `MetaTrader5` Python package and a running MT5
terminal, which only exists on Windows (or under Wine). The import is
therefore optional: everything else in goldbot (backtesting, the paper
broker, strategy/risk logic) works without it installed.

This adapter is intentionally minimal and un-battle-tested — treat it as
a starting point, run it against a demo account first, and only point it
at a live account once you've verified fills/PnL match your expectations
in `docs/` or your own logs. Never hardcode credentials here; they are
read from environment variables via `goldbot.config.mt5_credentials_from_env`.
"""

from __future__ import annotations

import logging
from datetime import datetime

from goldbot.broker.base import Broker, Position, Side
from goldbot.config import BrokerConfig

logger = logging.getLogger(__name__)

try:
    import MetaTrader5 as mt5  # type: ignore
except ImportError:  # pragma: no cover - exercised only where MT5 is installed
    mt5 = None


class MT5Broker(Broker):
    def __init__(self, config: BrokerConfig, symbol: str, credentials: dict):
        if mt5 is None:
            raise RuntimeError(
                "The MetaTrader5 package is not installed. It only works on "
                "Windows with an MT5 terminal. Install it with "
                "`pip install MetaTrader5` on a supported platform, or use "
                "broker.kind='paper' for backtesting/paper trading."
            )

        self.config = config
        self.symbol = symbol
        self._ids: dict[int, int] = {}  # our Position.id -> MT5 ticket

        if not mt5.initialize(
            login=int(credentials["login"]) if credentials.get("login") else None,
            password=credentials.get("password"),
            server=credentials.get("server"),
        ):
            raise RuntimeError(f"MT5 initialize() failed: {mt5.last_error()}")

        if not mt5.symbol_select(self.symbol, True):
            raise RuntimeError(f"MT5 could not select symbol {self.symbol}")

        self._next_id = 1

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

        order_type = mt5.ORDER_TYPE_BUY if side is Side.LONG else mt5.ORDER_TYPE_SELL
        entry_price = tick.ask if side is Side.LONG else tick.bid
        sl_price = entry_price - sl_distance if side is Side.LONG else entry_price + sl_distance
        tp_price = entry_price + tp_distance if side is Side.LONG else entry_price - tp_distance

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": self.symbol,
            "volume": lots,
            "type": order_type,
            "price": entry_price,
            "sl": sl_price,
            "tp": tp_price,
            "deviation": 10,
            "magic": 20240101,
            "comment": "goldbot",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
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
            "price": close_price,
            "deviation": 10,
            "magic": 20240101,
            "comment": "goldbot-close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }
        result = mt5.order_send(request)
        if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"MT5 close order_send failed: {result}")

        diff = close_price - position.entry_price
        if position.side is Side.SHORT:
            diff = -diff
        pnl = diff * position.lots * 100.0  # MT5 reports the authoritative pnl via account_info/history
        logger.info("Closed position %s @ %s (approx pnl=%.2f)", position.id, close_price, pnl)
        return pnl
