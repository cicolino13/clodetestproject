from datetime import date

from goldbot.config import RiskConfig
from goldbot.risk.manager import RiskManager


def test_position_size_respects_risk_percent():
    config = RiskConfig(risk_per_trade_pct=1.0, contract_size=100, min_lot=0.01, max_lot=10, lot_step=0.01)
    risk = RiskManager(config)

    # Risking 1% of 10,000 = 100. SL distance of $2 * 100 oz/lot = $200/lot risk.
    # -> 0.5 lots.
    lots = risk.position_size_lots(equity=10_000, sl_distance_price=2.0)
    assert lots == 0.5


def test_position_size_clamped_to_min_lot():
    config = RiskConfig(risk_per_trade_pct=0.01, contract_size=100, min_lot=0.01, max_lot=10, lot_step=0.01)
    risk = RiskManager(config)
    lots = risk.position_size_lots(equity=1_000, sl_distance_price=50.0)
    assert lots == config.min_lot


def test_position_size_clamped_to_max_lot():
    config = RiskConfig(risk_per_trade_pct=50.0, contract_size=100, min_lot=0.01, max_lot=2.0, lot_step=0.01)
    risk = RiskManager(config)
    lots = risk.position_size_lots(equity=1_000_000, sl_distance_price=1.0)
    assert lots == config.max_lot


def test_daily_loss_limit_halts_trading():
    config = RiskConfig(max_daily_loss_pct=2.0, max_concurrent_positions=1)
    risk = RiskManager(config)
    today = date(2024, 1, 1)
    risk.start_of_day(today, equity=10_000)

    assert risk.can_open_position(0, today, 10_000) is True

    risk.record_closed_trade_pnl(-250.0)  # 2.5% loss, exceeds 2% cap
    assert risk.trading_halted() is True
    assert risk.can_open_position(0, today, 9_750) is False


def test_daily_loss_resets_on_new_day():
    config = RiskConfig(max_daily_loss_pct=2.0)
    risk = RiskManager(config)
    day1 = date(2024, 1, 1)
    day2 = date(2024, 1, 2)

    risk.start_of_day(day1, equity=10_000)
    risk.record_closed_trade_pnl(-300.0)
    assert risk.trading_halted() is True

    risk.start_of_day(day2, equity=9_700)
    assert risk.trading_halted() is False


def test_can_open_position_respects_max_concurrent():
    config = RiskConfig(max_concurrent_positions=2)
    risk = RiskManager(config)
    today = date(2024, 1, 1)
    risk.start_of_day(today, equity=10_000)

    assert risk.can_open_position(1, today, 10_000) is True
    assert risk.can_open_position(2, today, 10_000) is False
