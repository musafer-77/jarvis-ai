"""Recent news-headline tool backed by the news adapter."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools import BaseTool, ToolSpec

from jarvis_ext.data import get_news_provider
from jarvis_ext.data.news import (
    OFFICIAL_NEWS_SOURCES,
    NewsError,
    NewsItem,
    NewsProvider,
)

_TOOL_NAME = "news"
_ACTIONS = ("headlines",)


@ToolRegistry.register(_TOOL_NAME)
class NewsTool(BaseTool):
    """Read recent headlines from the configured RSS provider."""

    tool_id = _TOOL_NAME
    is_local = False

    def __init__(self, *, provider: NewsProvider | None = None) -> None:
        self._provider = provider

    def _get_provider(self) -> NewsProvider:
        if self._provider is None:
            self._provider = get_news_provider()
        return self._provider

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=_TOOL_NAME,
            description=(
                "List recent headlines from official and market RSS feeds, "
                "including source provenance for exact duplicates. Headlines "
                "are third-party context only; JARVIS does not truth-verify, "
                "sentiment-score, or trade on them."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": list(_ACTIONS),
                        "description": "Read recent headlines.",
                    },
                    "hours": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 720,
                        "default": 24,
                        "description": "Lookback window in hours.",
                    },
                    "limit": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 50,
                        "default": 20,
                        "description": "Maximum number of headlines.",
                    },
                },
                "required": ["action"],
                "additionalProperties": False,
            },
            category="finance",
            latency_estimate=2.0,
            timeout_seconds=45.0,
            required_capabilities=["network:fetch"],
            metadata={"provider": "news_adapter"},
        )

    def execute(self, **params: Any) -> ToolResult:
        action = params.get("action", "headlines")
        if action not in _ACTIONS:
            return self._failure(f"action must be one of: {', '.join(_ACTIONS)}.")
        try:
            hours = _int(params.get("hours", 24), "hours")
            limit = _int(params.get("limit", 20), "limit")
            provider = self._get_provider()
            result = provider.headlines(hours=hours, limit=limit)
            payload = {
                "action": action,
                "hours": hours,
                "limit": limit,
                "count": len(result.items),
                "provider": result.provider or provider.name,
                "warnings": list(result.warnings),
                "items": [asdict(item) for item in result.items],
            }
        except (NewsError, ValueError) as exc:
            return self._failure(str(exc))
        except Exception:
            return self._failure("News lookup failed unexpectedly.")
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            success=True,
            metadata={
                "provider": payload["provider"],
                "action": action,
                "count": payload["count"],
                "warnings": payload["warnings"],
                **_source_metadata(result.items),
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


def _source_metadata(items: tuple[NewsItem, ...]) -> dict[str, object]:
    names = sorted(
        {
            name
            for item in items
            for name in item.source_names
            if name.strip()
        },
        key=str.casefold,
    )
    return {
        "sources": names,
        "source_count": len(names),
        "multi_source_items": sum(
            item.source_count >= 2 for item in items
        ),
        "official_source": any(
            set(item.source_names) & OFFICIAL_NEWS_SOURCES
            for item in items
        ),
    }


def _int(value: object, name: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer.")
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    if isinstance(value, int):
        return value
    raise ValueError(f"{name} must be an integer.")


__all__ = ["NewsTool"]
