"""Fixed forecast rule definitions and validation."""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

from jarvis_ext.data.price import utc_now
from jarvis_ext.forecast.types import (
    FORECAST_METHODOLOGY_VERSION,
    SUPPORTED_INTERVAL,
    Forecast,
    Rule,
)
from jarvis_ext.history.types import SnapshotHistoryRecord

GOLD_DIRECTION_5D_RULE_ID = "gold_direction_5d"
GOLD_DIRECTION_5D_RULE_VERSION = "v1"
GOLD_DIRECTION_5D_HORIZON_DAYS = 5
GOLD_DIRECTION_5D_PROBABILITIES = (
    ("buy_bias", 0.55),
    ("sell_bias", 0.45),
)

GOLD_DIRECTION_5D = Rule(
    rule_id=GOLD_DIRECTION_5D_RULE_ID,
    rule_version=GOLD_DIRECTION_5D_RULE_VERSION,
    domain="gold",
    question=(
        "Will {symbol} close higher on the first completed daily bar "
        "on or after the {deadline} deadline?"
    ),
    horizon_days=GOLD_DIRECTION_5D_HORIZON_DAYS,
    probabilities=GOLD_DIRECTION_5D_PROBABILITIES,
    methodology_version=FORECAST_METHODOLOGY_VERSION,
)

_RULES: dict[str, Rule] = {GOLD_DIRECTION_5D.rule_id: GOLD_DIRECTION_5D}


def rules() -> tuple[Rule, ...]:
    return tuple(_RULES.values())


def get_rule(rule_id: str) -> Rule:
    if not isinstance(rule_id, str) or not rule_id.strip():
        raise ValueError("rule_id must be a non-empty string.")
    rule = _RULES.get(rule_id)
    if rule is None:
        raise ValueError(f"unknown forecast rule: {rule_id}.")
    return rule


def build_forecast(
    record: SnapshotHistoryRecord,
    rule: Rule | None = None,
    *,
    issued_at: str | None = None,
) -> Forecast | None:
    resolved_rule = rule or GOLD_DIRECTION_5D
    if record.interval != SUPPORTED_INTERVAL:
        return None
    probability = resolved_rule.probability_for(record.bias)
    if probability is None:
        return None
    baseline_date = _baseline_date(record)
    if baseline_date is None:
        raise ValueError("snapshot has no usable baseline date.")
    if record.close <= 0:
        raise ValueError("snapshot close must be positive.")
    deadline = baseline_date + timedelta(days=resolved_rule.horizon_days)
    timestamp = issued_at or utc_now()
    forecast_id = _forecast_id(
        resolved_rule,
        record.symbol,
        baseline_date,
    )
    evidence = {
        "snapshot_id": record.id,
        "payload_sha256": record.payload_sha256,
        "symbol": record.symbol,
        "interval": record.interval,
        "baseline_date": baseline_date.isoformat(),
        "baseline_close": record.close,
        "bias": record.bias,
        "confidence": record.confidence,
        "regime": record.regime,
        "rule_id": resolved_rule.rule_id,
        "rule_version": resolved_rule.rule_version,
        "methodology_version": resolved_rule.methodology_version,
    }
    return Forecast(
        forecast_id=forecast_id,
        question=resolved_rule.question.format(
            symbol=record.symbol,
            deadline=deadline.isoformat(),
        ),
        rule_id=resolved_rule.rule_id,
        rule_version=resolved_rule.rule_version,
        domain=resolved_rule.domain,
        probability=probability,
        deadline=deadline.isoformat(),
        status="pending",
        evidence=evidence,
        methodology_version=resolved_rule.methodology_version,
        symbol=record.symbol,
        baseline_date=baseline_date.isoformat(),
        baseline_close=record.close,
        horizon_days=resolved_rule.horizon_days,
        issued_at=timestamp,
    )


def validate_forecast_for_rule(forecast: Forecast) -> None:
    rule = get_rule(forecast.rule_id)
    if forecast.rule_version != rule.rule_version:
        raise ValueError("forecast rule_version does not match the rule.")
    if forecast.methodology_version != rule.methodology_version:
        raise ValueError(
            "forecast methodology_version does not match the rule."
        )
    expected = rule.probability_for(str(forecast.evidence.get("bias", "")))
    if expected is None or forecast.probability != expected:
        raise ValueError(
            "forecast probability does not match the fixed rule table."
        )
    if forecast.horizon_days != rule.horizon_days:
        raise ValueError("forecast horizon does not match the rule.")
    baseline = date.fromisoformat(forecast.baseline_date)
    if date.fromisoformat(forecast.deadline) != baseline + timedelta(
        days=rule.horizon_days
    ):
        raise ValueError("forecast deadline does not match the rule horizon.")


def _forecast_id(rule: Rule, symbol: str, baseline_date: date) -> str:
    key = "|".join(
        (
            rule.rule_id,
            rule.rule_version,
            symbol,
            baseline_date.isoformat(),
            str(rule.horizon_days),
        )
    )
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return f"fc_{digest}"


def _baseline_date(record: SnapshotHistoryRecord) -> date | None:
    try:
        payload = json.loads(record.payload_json)
    except (TypeError, ValueError):
        payload = None
    if isinstance(payload, dict):
        technical = payload.get("technical")
        if isinstance(technical, dict):
            parsed = _parse_date(technical.get("as_of"))
            if parsed is not None:
                return parsed
    return _parse_date(record.generated_at)


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip()[:10])
    except ValueError:
        return None


__all__ = [
    "GOLD_DIRECTION_5D",
    "GOLD_DIRECTION_5D_HORIZON_DAYS",
    "GOLD_DIRECTION_5D_PROBABILITIES",
    "GOLD_DIRECTION_5D_RULE_ID",
    "GOLD_DIRECTION_5D_RULE_VERSION",
    "build_forecast",
    "get_rule",
    "rules",
    "validate_forecast_for_rule",
]
