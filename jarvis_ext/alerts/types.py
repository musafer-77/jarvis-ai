"""Alert records and delivery results."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

from jarvis_ext.history.types import ChangeSeverity, SnapshotChange

AlertSeverity = ChangeSeverity
SEVERITY_RANK: dict[AlertSeverity, int] = {
    "low": 0,
    "medium": 1,
    "high": 2,
}

AlertPriority = Literal["info", "normal", "high", "critical"]
PRIORITY_RANK: dict[AlertPriority, int] = {
    "info": 0,
    "normal": 1,
    "high": 2,
    "critical": 3,
}
_PRIORITY_ORDER: tuple[AlertPriority, ...] = (
    "info",
    "normal",
    "high",
    "critical",
)


def priority_for_severity(severity: AlertSeverity) -> AlertPriority:
    return {
        "low": "info",
        "medium": "normal",
        "high": "high",
    }.get(severity, "high")  # type: ignore[arg-type]


def next_priority(priority: AlertPriority) -> AlertPriority:
    index = _PRIORITY_ORDER.index(priority)
    return _PRIORITY_ORDER[min(index + 1, len(_PRIORITY_ORDER) - 1)]


class AlertError(RuntimeError):
    """Raised when an alert cannot be evaluated, stored, or delivered."""


@dataclass(frozen=True, slots=True)
class Alert:
    fingerprint: str
    severity: AlertSeverity
    title: str
    body: str
    record_id: int | None
    generated_at: str
    changes: tuple[SnapshotChange, ...] = ()
    priority: AlertPriority = "high"

    def __post_init__(self) -> None:
        if not self.fingerprint:
            raise ValueError("alert fingerprint must not be empty.")
        if self.severity not in SEVERITY_RANK:
            raise ValueError("alert severity is invalid.")
        if self.priority not in PRIORITY_RANK:
            raise ValueError("alert priority is invalid.")
        if not self.title.strip():
            raise ValueError("alert title must not be empty.")
        if not self.body.strip():
            raise ValueError("alert body must not be empty.")

    def to_dict(self) -> dict[str, object]:
        return {
            "fingerprint": self.fingerprint,
            "severity": self.severity,
            "priority": self.priority,
            "title": self.title,
            "body": self.body,
            "record_id": self.record_id,
            "generated_at": self.generated_at,
            "changes": [change.to_dict() for change in self.changes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Alert":
        raw_changes = data.get("changes")
        if not isinstance(raw_changes, list):
            raw_changes = []
        changes = tuple(
            SnapshotChange(
                field=str(item["field"]),
                previous=item.get("previous"),
                current=item.get("current"),
                severity=str(item["severity"]),  # type: ignore[arg-type]
                detail=str(item["detail"]),
            )
            for item in raw_changes
            if isinstance(item, dict)
        )
        record_id = data.get("record_id")
        severity = str(data["severity"])
        raw_priority = data.get("priority")
        priority = (
            str(raw_priority)
            if raw_priority is not None
            else priority_for_severity(severity)  # type: ignore[arg-type]
        )
        return cls(
            fingerprint=str(data["fingerprint"]),
            severity=severity,  # type: ignore[arg-type]
            title=str(data["title"]),
            body=str(data["body"]),
            record_id=int(str(record_id)) if record_id is not None else None,
            generated_at=str(data["generated_at"]),
            changes=changes,
            priority=priority,  # type: ignore[arg-type]
        )


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    sink: str
    ok: bool
    error: str | None = None

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class AlertReport:
    alert: Alert | None
    deliveries: tuple[DeliveryResult, ...] = ()
    retried: tuple[DeliveryResult, ...] = ()
    suppressed: str | None = None
    suppressed_priority: AlertPriority | None = None

    @property
    def delivered(self) -> tuple[DeliveryResult, ...]:
        return tuple(item for item in self.deliveries if item.ok)

    @property
    def failed(self) -> tuple[DeliveryResult, ...]:
        return tuple(item for item in self.deliveries if not item.ok)

    def to_dict(self) -> dict[str, object]:
        return {
            "alert": self.alert.to_dict() if self.alert else None,
            "deliveries": [item.to_dict() for item in self.deliveries],
            "retried": [item.to_dict() for item in self.retried],
            "suppressed": self.suppressed,
            "suppressed_priority": self.suppressed_priority,
        }


__all__ = [
    "Alert",
    "AlertError",
    "AlertPriority",
    "AlertReport",
    "AlertSeverity",
    "DeliveryResult",
    "PRIORITY_RANK",
    "SEVERITY_RANK",
    "next_priority",
    "priority_for_severity",
]
