from __future__ import annotations

import pytest

from jarvis_ext.ta.indicators import (
    atr,
    bollinger,
    directional_movement,
    ema,
    percentile_rank,
    roc,
    rsi,
    sma,
    swing_points,
)


def test_sma_values() -> None:
    assert sma([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]


def test_ema_seed_and_recurrence() -> None:
    assert ema([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]


def test_ema_returns_none_until_enough_values() -> None:
    assert ema([1, 2], 3) == [None, None]


def test_rsi_all_gains_is_100() -> None:
    assert rsi(list(range(1, 16)), 14)[-1] == pytest.approx(100.0)


def test_rsi_all_losses_is_0() -> None:
    assert rsi(list(range(15, 0, -1)), 14)[-1] == pytest.approx(0.0)


def test_rsi_flat_is_50() -> None:
    assert rsi([10.0] * 20, 14)[-1] == pytest.approx(50.0)


def test_atr_constant_range() -> None:
    values = atr([11.0] * 10, [9.0] * 10, [10.0] * 10, 3)
    assert values[:3] == [None, None, None]
    assert all(value == pytest.approx(2.0) for value in values[3:])


def test_bollinger_constant_series() -> None:
    middle, upper, lower = bollinger([10.0] * 20, 20, 2.0)
    assert middle[-1] == pytest.approx(10.0)
    assert upper[-1] == pytest.approx(10.0)
    assert lower[-1] == pytest.approx(10.0)


def test_roc_values() -> None:
    values = roc([1.0, 2.0, 4.0], 2)
    assert values[:2] == [None, None]
    assert values[-1] == pytest.approx(300.0)


def test_swing_points_on_zigzag() -> None:
    highs = [1, 2, 3, 2, 1, 2, 3, 2, 1]
    lows = [0, 1, 2, 1, 0, 1, 2, 1, 0]
    swing_highs, swing_lows = swing_points(highs, lows, 1)
    assert swing_highs == [2, 6]
    assert swing_lows == [4]


def test_percentile_rank() -> None:
    assert percentile_rank([1.0, 2.0, 3.0, 4.0], 3.0) == pytest.approx(62.5)
    assert percentile_rank([2.0, 2.0, 2.0], 2.0) == pytest.approx(50.0)
    assert percentile_rank([], 1.0) is None


def test_directional_movement_uptrend() -> None:
    highs = [101.0 + index for index in range(40)]
    lows = [99.0 + index for index in range(40)]
    closes = [100.0 + index for index in range(40)]
    plus_di, minus_di, adx = directional_movement(highs, lows, closes, 14)
    assert plus_di[-1] > minus_di[-1]
    assert adx[-1] > 50.0
    assert 0.0 <= adx[-1] <= 100.0


def test_directional_movement_downtrend() -> None:
    highs = [140.0 - index for index in range(40)]
    lows = [138.0 - index for index in range(40)]
    closes = [139.0 - index for index in range(40)]
    plus_di, minus_di, adx = directional_movement(highs, lows, closes, 14)
    assert minus_di[-1] > plus_di[-1]
    assert adx[-1] > 50.0


def test_directional_movement_flat_is_zero() -> None:
    plus_di, minus_di, adx = directional_movement(
        [11.0] * 40, [9.0] * 40, [10.0] * 40, 14
    )
    assert plus_di[-1] == pytest.approx(0.0)
    assert minus_di[-1] == pytest.approx(0.0)
    assert adx[-1] == pytest.approx(0.0)
