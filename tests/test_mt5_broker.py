"""Tests for the pure helper functions in the MT5 adapter. These don't
require the MetaTrader5 package or a running terminal -- everything
else in mt5_broker.py needs a live connection and is out of scope for
unit tests."""

from types import SimpleNamespace

from goldbot.broker.mt5_broker import normalize_volume, pick_filling_type

FAKE_MT5 = SimpleNamespace(
    SYMBOL_FILLING_FOK=1,
    SYMBOL_FILLING_IOC=2,
    ORDER_FILLING_FOK="FOK",
    ORDER_FILLING_IOC="IOC",
    ORDER_FILLING_RETURN="RETURN",
)


def test_pick_filling_type_prefers_fok_when_available():
    assert pick_filling_type(FAKE_MT5, filling_mode=1 | 2) == "FOK"


def test_pick_filling_type_falls_back_to_ioc():
    assert pick_filling_type(FAKE_MT5, filling_mode=2) == "IOC"


def test_pick_filling_type_falls_back_to_return_when_neither_supported():
    assert pick_filling_type(FAKE_MT5, filling_mode=0) == "RETURN"


def test_normalize_volume_rounds_to_step():
    assert normalize_volume(volume_min=0.01, volume_max=5.0, volume_step=0.01, lots=0.123) == 0.12


def test_normalize_volume_clamps_to_min():
    assert normalize_volume(volume_min=0.1, volume_max=5.0, volume_step=0.1, lots=0.02) == 0.1


def test_normalize_volume_clamps_to_max():
    assert normalize_volume(volume_min=0.01, volume_max=2.0, volume_step=0.01, lots=10.0) == 2.0


def test_normalize_volume_handles_coarse_step():
    # A broker that only allows whole lots.
    assert normalize_volume(volume_min=1.0, volume_max=10.0, volume_step=1.0, lots=0.6) == 1.0
