"""Convert Gold Snapshots into stored history records."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone

from jarvis_ext.history.types import SnapshotHistoryRecord
from jarvis_ext.snapshot.types import GoldSnapshot


def snapshot_payload_json(snapshot: GoldSnapshot) -> str:
    return json.dumps(
        asdict(snapshot),
        ensure_ascii=True,
        sort_keys=True,
        default=str,
    )


def payload_sha256(payload_json: str) -> str:
    return hashlib.sha256(payload_json.encode("utf-8")).hexdigest()


def record_from_snapshot(
    snapshot: GoldSnapshot,
    *,
    recorded_at: str | None = None,
) -> SnapshotHistoryRecord:
    payload_json = snapshot_payload_json(snapshot)
    surprise_context = snapshot.surprise_context
    surprise_events = len(surprise_context.events) if surprise_context else 0
    reaction_events = (
        sum(
            1
            for event in surprise_context.events
            if event.reaction is not None
        )
        if surprise_context
        else 0
    )
    event_risk = snapshot.event_risk
    return SnapshotHistoryRecord(
        id=None,
        recorded_at=recorded_at
        or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        generated_at=snapshot.generated_at,
        rules_version=snapshot.rules_version,
        symbol=snapshot.symbol,
        interval=snapshot.interval,
        bias=snapshot.bias,
        confidence=snapshot.confidence,
        regime=snapshot.technical.regime,
        close=snapshot.technical.close,
        change_pct=snapshot.technical.change_pct,
        event_risk_level=event_risk.level if event_risk else None,
        event_blackout=event_risk.blackout if event_risk else False,
        missing_count=len(snapshot.missing),
        warning_count=len(snapshot.quality.warnings),
        surprise_events=surprise_events,
        reaction_events=reaction_events,
        payload_sha256=payload_sha256(payload_json),
        payload_json=payload_json,
    )


__all__ = [
    "payload_sha256",
    "record_from_snapshot",
    "snapshot_payload_json",
]
