from __future__ import annotations

from dataclasses import replace

from jarvis_ext.ta import TAParameters
from jarvis_ext.ta.profiles import (
    FOUR_HOUR_STALE_AFTER_BARS,
    resolve_ta_parameters,
)


def test_daily_profile_matches_default() -> None:
    assert resolve_ta_parameters("1day") == TAParameters()


def test_weekly_profile_keeps_default_thresholds() -> None:
    assert resolve_ta_parameters("1week") == TAParameters()


def test_four_hour_profile_only_changes_staleness() -> None:
    expected = replace(
        TAParameters(),
        stale_after_bars=FOUR_HOUR_STALE_AFTER_BARS,
    )
    assert resolve_ta_parameters("4h") == expected


def test_interval_is_normalized() -> None:
    assert resolve_ta_parameters(" 4H ") == resolve_ta_parameters("4h")


def test_unknown_interval_falls_back_to_daily() -> None:
    assert resolve_ta_parameters("15min") == TAParameters()
    assert resolve_ta_parameters("") == TAParameters()


def test_explicit_base_wins() -> None:
    override = TAParameters(rsi_bull=60.0, rsi_bear=40.0)
    assert resolve_ta_parameters("4h", base=override) is override
