"""Forecast issuance and scorecard assembly over the local journal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from jarvis_ext.forecast.rules import (
    build_forecast,
    get_rule,
    rules,
    validate_forecast_for_rule,
)
from jarvis_ext.forecast.scorecard import build_scorecard
from jarvis_ext.forecast.store import ForecastStore
from jarvis_ext.forecast.types import Forecast, Rule, Scorecard
from jarvis_ext.history.types import SnapshotHistoryRecord


@dataclass(frozen=True, slots=True)
class ForecastIssueReport:
    forecasts: tuple[Forecast, ...] = ()
    created: int = 0
    existing: int = 0
    skipped: int = 0
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "forecasts": [item.to_dict() for item in self.forecasts],
            "created": self.created,
            "existing": self.existing,
            "skipped": self.skipped,
            "warnings": list(self.warnings),
        }


def issue_forecasts(
    record: SnapshotHistoryRecord | None,
    store: ForecastStore,
    *,
    rule_ids: Iterable[str] | None = None,
    issued_at: str | None = None,
    persist: bool = True,
) -> ForecastIssueReport:
    if record is None:
        return ForecastIssueReport(
            warnings=("No saved snapshots are available to issue forecasts.",)
        )
    selected = _select_rules(rule_ids)
    forecasts: list[Forecast] = []
    warnings: list[str] = []
    created = 0
    existing = 0
    skipped = 0
    for rule in selected:
        try:
            forecast = build_forecast(record, rule, issued_at=issued_at)
        except ValueError as exc:
            warnings.append(f"{rule.rule_id}: {exc}")
            continue
        if forecast is None:
            skipped += 1
            continue
        validate_forecast_for_rule(forecast)
        if not persist:
            forecasts.append(forecast)
            continue
        saved, was_created = store.save(forecast)
        forecasts.append(saved)
        if was_created:
            created += 1
        else:
            existing += 1
    if not forecasts and not warnings:
        warnings.append(
            "No eligible directional snapshot was available for the selected "
            "forecast rules."
        )
    return ForecastIssueReport(
        forecasts=tuple(forecasts),
        created=created,
        existing=existing,
        skipped=skipped,
        warnings=tuple(warnings),
    )


def load_scorecard(
    store: ForecastStore,
    *,
    min_families: int = 30,
    min_yes: int = 5,
    min_no: int = 5,
    generated_at: str | None = None,
) -> Scorecard:
    return build_scorecard(
        store.latest(),
        store.resolutions(),
        min_families=min_families,
        min_yes=min_yes,
        min_no=min_no,
        generated_at=generated_at,
    )


def _select_rules(rule_ids: Iterable[str] | None) -> tuple[Rule, ...]:
    if rule_ids is None:
        return rules()
    selected: list[Rule] = []
    seen: set[str] = set()
    for rule_id in rule_ids:
        rule = get_rule(rule_id)
        if rule.rule_id in seen:
            continue
        seen.add(rule.rule_id)
        selected.append(rule)
    if not selected:
        return rules()
    return tuple(selected)


__all__ = [
    "ForecastIssueReport",
    "issue_forecasts",
    "load_scorecard",
]
