"""Alert delivery sinks."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from jarvis_ext.alerts.paths import default_alert_log_path
from jarvis_ext.alerts.types import Alert, AlertError

TELEGRAM_TOKEN_ENV = "TELEGRAM_BOT_TOKEN"
TELEGRAM_CHAT_ID_ENV = "TELEGRAM_CHAT_ID"


class AlertSink(Protocol):
    name: str

    def send(self, alert: Alert) -> None:
        """Deliver one alert or raise AlertError."""


class LogAlertSink:
    name = "log"

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else default_alert_log_path()

    def send(self, alert: Alert) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "sent_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "sink": self.name,
            "alert": alert.to_dict(),
        }
        try:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(
                        record,
                        ensure_ascii=True,
                        sort_keys=True,
                        default=str,
                    )
                    + "\n"
                )
        except OSError as exc:
            raise AlertError("local alert log could not be written.") from exc


class TelegramAlertSink:
    name = "telegram"

    def __init__(
        self,
        bot_token: str,
        chat_id: str,
        *,
        channel: object | None = None,
    ) -> None:
        if not bot_token.strip():
            raise ValueError("Telegram bot token must not be empty.")
        if not chat_id.strip():
            raise ValueError("Telegram chat id must not be empty.")
        self._bot_token = bot_token
        self._chat_id = chat_id
        self._channel = channel

    def send(self, alert: Alert) -> None:
        channel = self._channel or self._build_channel()
        try:
            sent = channel.send(  # type: ignore[attr-defined]
                self._chat_id,
                f"{alert.title}\n\n{alert.body}",
            )
        except Exception as exc:
            raise AlertError(
                f"Telegram delivery failed ({type(exc).__name__})."
            ) from exc
        if not sent:
            raise AlertError("Telegram delivery failed.")

    def _build_channel(self) -> object:
        from openjarvis.channels.telegram import TelegramChannel

        self._channel = TelegramChannel(
            bot_token=self._bot_token,
            parse_mode="",
        )
        return self._channel


def telegram_configured(env: dict[str, str] | None = None) -> bool:
    values = os.environ if env is None else env
    return bool(
        values.get(TELEGRAM_TOKEN_ENV, "").strip()
        and values.get(TELEGRAM_CHAT_ID_ENV, "").strip()
    )


def build_sinks(
    *,
    telegram_enabled: bool = False,
    log_path: str | Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[AlertSink, ...]:
    sinks: list[AlertSink] = [LogAlertSink(log_path)]
    if not telegram_enabled:
        return tuple(sinks)
    values = os.environ if env is None else env
    token = values.get(TELEGRAM_TOKEN_ENV, "").strip()
    chat_id = values.get(TELEGRAM_CHAT_ID_ENV, "").strip()
    if token and chat_id:
        sinks.append(TelegramAlertSink(token, chat_id))
    return tuple(sinks)


__all__ = [
    "AlertSink",
    "LogAlertSink",
    "TELEGRAM_CHAT_ID_ENV",
    "TELEGRAM_TOKEN_ENV",
    "TelegramAlertSink",
    "build_sinks",
    "telegram_configured",
]
