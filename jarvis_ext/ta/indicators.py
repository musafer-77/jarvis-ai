"""Pure deterministic indicator functions used by the TA engine."""

from __future__ import annotations

import math
from typing import Sequence


def sma(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive.")
    output: list[float | None] = [None] * len(values)
    running = 0.0
    for index, value in enumerate(values):
        running += value
        if index >= period:
            running -= values[index - period]
        if index >= period - 1:
            output[index] = running / period
    return output


def ema(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive.")
    output: list[float | None] = [None] * len(values)
    if len(values) < period:
        return output
    seed = sum(values[:period]) / period
    output[period - 1] = seed
    multiplier = 2.0 / (period + 1.0)
    previous = seed
    for index in range(period, len(values)):
        previous = values[index] * multiplier + previous * (1.0 - multiplier)
        output[index] = previous
    return output


def _rsi_value(average_gain: float, average_loss: float) -> float:
    if average_gain <= 0 and average_loss <= 0:
        return 50.0
    if average_loss <= 0:
        return 100.0
    if average_gain <= 0:
        return 0.0
    relative_strength = average_gain / average_loss
    return 100.0 - (100.0 / (1.0 + relative_strength))


def rsi(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive.")
    output: list[float | None] = [None] * len(values)
    if len(values) <= period:
        return output
    gains = 0.0
    losses = 0.0
    for index in range(1, period + 1):
        change = values[index] - values[index - 1]
        gains += max(change, 0.0)
        losses += max(-change, 0.0)
    average_gain = gains / period
    average_loss = losses / period
    output[period] = _rsi_value(average_gain, average_loss)
    for index in range(period + 1, len(values)):
        change = values[index] - values[index - 1]
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        average_gain = (average_gain * (period - 1) + gain) / period
        average_loss = (average_loss * (period - 1) + loss) / period
        output[index] = _rsi_value(average_gain, average_loss)
    return output


def true_range(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
) -> list[float | None]:
    output: list[float | None] = [None] * len(highs)
    for index in range(1, len(highs)):
        output[index] = max(
            highs[index] - lows[index],
            abs(highs[index] - closes[index - 1]),
            abs(lows[index] - closes[index - 1]),
        )
    return output


def atr(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    period: int,
) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive.")
    ranges = true_range(highs, lows, closes)
    output: list[float | None] = [None] * len(highs)
    if len(highs) <= period:
        return output
    seed_values = [value for value in ranges[1 : period + 1] if value is not None]
    if len(seed_values) != period:
        return output
    previous = sum(seed_values) / period
    output[period] = previous
    for index in range(period + 1, len(highs)):
        current = ranges[index]
        if current is None:
            output[index] = previous
            continue
        previous = (previous * (period - 1) + current) / period
        output[index] = previous
    return output


def directional_movement(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    period: int,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    if period <= 0:
        raise ValueError("period must be positive.")
    length = len(highs)
    plus_di: list[float | None] = [None] * length
    minus_di: list[float | None] = [None] * length
    adx: list[float | None] = [None] * length
    if length <= period:
        return plus_di, minus_di, adx

    plus_dm = [0.0] * length
    minus_dm = [0.0] * length
    ranges = [0.0] * length
    for index in range(1, length):
        up_move = highs[index] - highs[index - 1]
        down_move = lows[index - 1] - lows[index]
        plus_dm[index] = up_move if up_move > down_move and up_move > 0 else 0.0
        minus_dm[index] = down_move if down_move > up_move and down_move > 0 else 0.0
        ranges[index] = max(
            highs[index] - lows[index],
            abs(highs[index] - closes[index - 1]),
            abs(lows[index] - closes[index - 1]),
        )

    smoothed_range = sum(ranges[1 : period + 1])
    smoothed_plus = sum(plus_dm[1 : period + 1])
    smoothed_minus = sum(minus_dm[1 : period + 1])

    def di_values(
        range_value: float, plus_value: float, minus_value: float
    ) -> tuple[float, float]:
        if range_value <= 0:
            return 0.0, 0.0
        return (
            100.0 * plus_value / range_value,
            100.0 * minus_value / range_value,
        )

    def dx_value(plus_value: float, minus_value: float) -> float:
        total = plus_value + minus_value
        if total <= 0:
            return 0.0
        return 100.0 * abs(plus_value - minus_value) / total

    plus_value, minus_value = di_values(
        smoothed_range, smoothed_plus, smoothed_minus
    )
    plus_di[period] = plus_value
    minus_di[period] = minus_value
    dx_values = [dx_value(plus_value, minus_value)]

    for index in range(period + 1, length):
        smoothed_range = smoothed_range - smoothed_range / period + ranges[index]
        smoothed_plus = smoothed_plus - smoothed_plus / period + plus_dm[index]
        smoothed_minus = smoothed_minus - smoothed_minus / period + minus_dm[index]
        plus_value, minus_value = di_values(
            smoothed_range, smoothed_plus, smoothed_minus
        )
        plus_di[index] = plus_value
        minus_di[index] = minus_value
        dx_values.append(dx_value(plus_value, minus_value))

    first_adx_index = 2 * period - 1
    if first_adx_index >= length or len(dx_values) < period:
        return plus_di, minus_di, adx
    previous = sum(dx_values[:period]) / period
    adx[first_adx_index] = previous
    for index in range(first_adx_index + 1, length):
        dx_index = index - period
        if dx_index >= len(dx_values):
            break
        previous = (previous * (period - 1) + dx_values[dx_index]) / period
        adx[index] = previous
    return plus_di, minus_di, adx


def bollinger(
    values: Sequence[float],
    period: int,
    multiplier: float,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    if period <= 0:
        raise ValueError("period must be positive.")
    middle: list[float | None] = [None] * len(values)
    upper: list[float | None] = [None] * len(values)
    lower: list[float | None] = [None] * len(values)
    for index in range(period - 1, len(values)):
        window = values[index - period + 1 : index + 1]
        mean = sum(window) / period
        variance = sum((value - mean) ** 2 for value in window) / period
        deviation = math.sqrt(variance)
        middle[index] = mean
        upper[index] = mean + multiplier * deviation
        lower[index] = mean - multiplier * deviation
    return middle, upper, lower


def roc(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive.")
    output: list[float | None] = [None] * len(values)
    for index in range(period, len(values)):
        base = values[index - period]
        if base != 0:
            output[index] = (values[index] / base - 1.0) * 100.0
    return output


def swing_points(
    highs: Sequence[float],
    lows: Sequence[float],
    lookback: int,
) -> tuple[list[int], list[int]]:
    if lookback <= 0:
        raise ValueError("lookback must be positive.")
    swing_highs: list[int] = []
    swing_lows: list[int] = []
    for index in range(lookback, len(highs) - lookback):
        left_highs = highs[index - lookback : index]
        right_highs = highs[index + 1 : index + lookback + 1]
        if highs[index] > max(left_highs) and highs[index] > max(right_highs):
            swing_highs.append(index)
        left_lows = lows[index - lookback : index]
        right_lows = lows[index + 1 : index + lookback + 1]
        if lows[index] < min(left_lows) and lows[index] < min(right_lows):
            swing_lows.append(index)
    return swing_highs, swing_lows


def percentile_rank(values: Sequence[float], value: float) -> float | None:
    if not values:
        return None
    less = sum(1 for item in values if item < value)
    equal = sum(1 for item in values if item == value)
    return 100.0 * (less + 0.5 * equal) / len(values)


__all__ = [
    "atr",
    "bollinger",
    "directional_movement",
    "ema",
    "percentile_rank",
    "roc",
    "rsi",
    "sma",
    "swing_points",
    "true_range",
]
