"""Deterministic CFTC COT context assembly."""

from __future__ import annotations

from datetime import datetime, timezone

from jarvis_ext.cot.types import CotContext, CotWeek
from jarvis_ext.data.cot import CotError, CotReport, CotResult


def build_cot_context(
    result: CotResult,
    *,
    as_of: datetime | str | None = None,
    symbol: str = "XAU/USD",
    max_weeks: int = 12,
) -> CotContext:
    if not isinstance(result, CotResult):
        raise CotError("COT result is invalid.")
    if isinstance(max_weeks, bool) or not isinstance(max_weeks, int):
        raise CotError("max_weeks must be an integer.")
    if not 1 <= max_weeks <= 52:
        raise CotError("max_weeks must be between 1 and 52.")
    clock = _as_of(as_of)
    eligible = [
        report for report in result.reports if report.report_date <= clock.date()
    ]
    if not eligible:
        raise CotError("No COT report is available on or before the as-of time.")
    eligible.sort(key=lambda report: report.report_date, reverse=True)
    latest = eligible[0]
    prior = eligible[1] if len(eligible) > 1 else None
    lag_days = (clock.date() - latest.report_date).days
    warnings = list(result.warnings)
    if lag_days > 10:
        warnings.append(
            f"Latest CFTC report is {lag_days} days old; weekly positions "
            "may not reflect the latest market move."
        )
    if prior is None:
        warnings.append("Prior CFTC week is unavailable; weekly changes omitted.")
    weeks = tuple(
        _week(report) for report in eligible[:max_weeks]
    )
    fetched_at = result.fetched_at or clock.isoformat(timespec="seconds")
    return CotContext(
        symbol=symbol,
        market=latest.market,
        contract_code=latest.contract_code,
        report_date=latest.report_date.isoformat(),
        as_of=clock.isoformat(timespec="seconds"),
        lag_days=lag_days,
        open_interest=latest.open_interest,
        noncommercial_long=latest.noncommercial_long,
        noncommercial_short=latest.noncommercial_short,
        noncommercial_spread=latest.noncommercial_spread,
        noncommercial_net=latest.noncommercial_net,
        noncommercial_net_pct_open_interest=(
            latest.noncommercial_net_pct_open_interest
        ),
        noncommercial_long_short_ratio=_ratio(latest),
        commercial_long=latest.commercial_long,
        commercial_short=latest.commercial_short,
        commercial_net=latest.commercial_net,
        nonreportable_long=latest.nonreportable_long,
        nonreportable_short=latest.nonreportable_short,
        nonreportable_net=latest.nonreportable_net,
        prior_report_date=(
            prior.report_date.isoformat() if prior is not None else None
        ),
        open_interest_change=(
            latest.open_interest - prior.open_interest
            if prior is not None
            else None
        ),
        noncommercial_long_change=(
            latest.noncommercial_long - prior.noncommercial_long
            if prior is not None
            else None
        ),
        noncommercial_short_change=(
            latest.noncommercial_short - prior.noncommercial_short
            if prior is not None
            else None
        ),
        noncommercial_net_change=(
            latest.noncommercial_net - prior.noncommercial_net
            if prior is not None
            else None
        ),
        commercial_net_change=(
            latest.commercial_net - prior.commercial_net
            if prior is not None
            else None
        ),
        nonreportable_net_change=(
            latest.nonreportable_net - prior.nonreportable_net
            if prior is not None
            else None
        ),
        weeks=weeks,
        source=result.source,
        source_url=result.source_url,
        fetched_at=fetched_at,
        warnings=tuple(warnings),
    )


def _week(report: CotReport) -> CotWeek:
    return CotWeek(
        report_date=report.report_date.isoformat(),
        open_interest=report.open_interest,
        noncommercial_long=report.noncommercial_long,
        noncommercial_short=report.noncommercial_short,
        noncommercial_net=report.noncommercial_net,
        noncommercial_net_pct_open_interest=(
            report.noncommercial_net_pct_open_interest
        ),
    )


def _ratio(report: CotReport) -> float | None:
    if report.noncommercial_short <= 0:
        return None
    return round(
        report.noncommercial_long / report.noncommercial_short,
        4,
    )


def _as_of(value: datetime | str | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError:
            raise CotError("as_of must be an ISO datetime.") from None
    else:
        raise CotError("as_of must be a datetime or ISO datetime string.")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


__all__ = ["build_cot_context"]
