"""Local alert evaluation and delivery."""

from __future__ import annotations

from jarvis_ext.alerts.paths import (
    ALERT_LOG_ENV,
    ALERT_STATE_DB_ENV,
    default_alert_log_path,
    default_alert_state_path,
)
from jarvis_ext.alerts.policy import AlertParameters, AlertPolicy
from jarvis_ext.alerts.render import render_alert_body, render_alert_title
from jarvis_ext.alerts.service import AlertService
from jarvis_ext.alerts.sinks import (
    AlertSink,
    LogAlertSink,
    TelegramAlertSink,
    build_sinks,
    telegram_configured,
)
from jarvis_ext.alerts.state import (
    SCHEMA_VERSION,
    AlertCondition,
    AlertStateStore,
    PendingDelivery,
)
from jarvis_ext.alerts.types import (
    PRIORITY_RANK,
    Alert,
    AlertError,
    AlertPriority,
    AlertReport,
    AlertSeverity,
    DeliveryResult,
    SEVERITY_RANK,
    next_priority,
    priority_for_severity,
)

__all__ = [
    "ALERT_LOG_ENV",
    "ALERT_STATE_DB_ENV",
    "SCHEMA_VERSION",
    "Alert",
    "AlertCondition",
    "AlertError",
    "AlertParameters",
    "AlertPolicy",
    "AlertPriority",
    "AlertReport",
    "AlertService",
    "AlertSeverity",
    "AlertSink",
    "AlertStateStore",
    "DeliveryResult",
    "LogAlertSink",
    "PRIORITY_RANK",
    "PendingDelivery",
    "SEVERITY_RANK",
    "TelegramAlertSink",
    "build_sinks",
    "default_alert_log_path",
    "default_alert_state_path",
    "next_priority",
    "priority_for_severity",
    "render_alert_body",
    "render_alert_title",
    "telegram_configured",
]
