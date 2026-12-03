"""Economic calendar tool backed by the calendar adapter."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools import BaseTool, ToolSpec

from jarvis_ext.data import get_calendar_provider
from jarvis_ext.data.calendar import CalendarError, CalendarProvider

_TOOL_NAME = "economic_calendar"
_ACTIONS = ("upcoming",)


@ToolRegistry.register(_TOOL_NAME)
class EconomicCalendarTool(BaseTool):
    """Read upcoming economic-calendar events from the fallback provider."""

    tool_id = _TOOL_NAME
    is_local = False

    def __init__(self, *, provider: CalendarProvider | None = None) -> None:
        self._provider = provider

    def _get_provider(self) -> CalendarProvider:
        if self._provider is None:
            self._provider = get_calendar_provider()
        return self._provider

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=_TOOL_NAME,
            description=(
                "List upcoming economic-calendar events from ShowMyTrades with "
                "an FXMacroData USD fallback. Times are UTC, data is third-party, "
                "and events can change."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": list(_ACTIONS),
                        "description": "Read upcoming events.",
                    },
                    "currency": {
                        "type": "string",
                        "default": "USD",
                        "description": "Comma-separated currency codes.",
                    },
                    "impact": {
                        "type": "string",
                        "default": "high,medium",
                        "description": "Comma-separated impact levels.",
                    },
                    "hours": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 720,
                        "default": 24,
                        "description": "Forward window in hours.",
                    },
                    "lookback_hours": {
                        "type": "integer",
                        "minimum": 0,
                        "maximum": 720,
                        "default": 6,
                        "description": "Past window for released events.",
                    },
                },
                "required": ["action"],
                "additionalProperties": False,
            },
            category="finance",
            latency_estimate=1.0,
            timeout_seconds=30.0,
            required_capabilities=["network:fetch"],
            metadata={"provider": "calendar_adapter"},
        )

    def execute(self, **params: Any) -> ToolResult:
        action = params.get("action", "upcoming")
        if action not in _ACTIONS:
            return self._failure(f"action must be one of: {', '.join(_ACTIONS)}.")
        try:
            currencies = _csv(params.get("currency") or "USD")
            impacts = _csv(params.get("impact") or "high,medium")
            hours = _int(params.get("hours", 24), "hours")
            lookback = _int(
                params.get("lookback_hours", 6), "lookback_hours"
            )
            provider = self._get_provider()
            events = provider.events(
                currencies=currencies,
                impacts=impacts,
                hours=hours,
                lookback_hours=lookback,
            )
            result = {
                "action": action,
                "currencies": list(currencies),
                "impacts": list(impacts),
                "hours": hours,
                "lookback_hours": lookback,
                "count": len(events),
                "provider": provider.name,
                "events": [asdict(event) for event in events],
            }
        except (CalendarError, ValueError) as exc:
            return self._failure(str(exc))
        except Exception:
            return self._failure("Economic-calendar lookup failed unexpectedly.")
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            success=True,
            metadata={
                "provider": provider.name,
                "action": action,
                "count": len(events),
            },
        )

    @staticmethod
    def _failure(message: str) -> ToolResult:
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(
                {"error": message},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            success=False,
        )


def _csv(value: object) -> tuple[str, ...]:
    if not isinstance(value, str):
        raise ValueError("currency/impact must be comma-separated text.")
    items = tuple(item.strip() for item in value.split(",") if item.strip())
    if not items:
        raise ValueError("currency/impact must not be empty.")
    return items


def _int(value: object, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer.")
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    if isinstance(value, int):
        return value
    raise ValueError(f"{name} must be an integer.")


__all__ = ["EconomicCalendarTool"]
