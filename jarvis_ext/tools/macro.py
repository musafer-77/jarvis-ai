"""Macro tool for the DXY proxy and US Treasury yields."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools import BaseTool, ToolSpec

from jarvis_ext.data import get_macro_provider
from jarvis_ext.data.macro import MACRO_SYMBOLS, MacroProvider, normalize_macro
from jarvis_ext.data.price import (
    PriceError,
    validate_macro_quote,
    validate_macro_series,
)

_TOOL_NAME = "macro"
_ACTIONS = ("quote", "series")


@ToolRegistry.register(_TOOL_NAME)
class MacroTool(BaseTool):
    """Read the DXY proxy or US Treasury yields from a macro provider."""

    tool_id = _TOOL_NAME
    is_local = False

    def __init__(self, *, provider: MacroProvider | None = None) -> None:
        self._provider = provider

    def _get_provider(self) -> MacroProvider:
        if self._provider is None:
            self._provider = get_macro_provider()
        return self._provider

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=_TOOL_NAME,
            description=(
                "Read a DXY proxy (Yahoo DX-Y.NYB), US Treasury yield proxies "
                "(Fed H.15 with Treasury fallback), or an EIA WTI crude proxy. "
                "This is third-party, unofficial/delayed market data, not "
                "official ICE data and not an official JARVIS value."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": list(_ACTIONS),
                        "description": "Quote the latest value or return a series.",
                    },
                    "symbol": {
                        "type": "string",
                        "enum": sorted(MACRO_SYMBOLS),
                        "description": "Macro proxy symbol.",
                    },
                    "range": {
                        "type": "string",
                        "description": "Series range such as 5d, 1mo or 1y.",
                    },
                    "interval": {
                        "type": "string",
                        "description": "Series interval such as 1d or 1h.",
                    },
                },
                "required": ["action", "symbol"],
                "additionalProperties": False,
            },
            category="finance",
            latency_estimate=1.0,
            timeout_seconds=30.0,
            required_capabilities=["network:fetch"],
            metadata={"provider": "macro_adapter"},
        )

    def execute(self, **params: Any) -> ToolResult:
        action = params.get("action")
        if action not in _ACTIONS:
            return self._failure(f"action must be one of: {', '.join(_ACTIONS)}.")
        try:
            symbol = normalize_macro(params.get("symbol"))
            provider = self._get_provider()
            if action == "quote":
                result = asdict(validate_macro_quote(provider.quote(symbol)))
            else:
                series = validate_macro_series(
                    provider.time_series(
                        symbol,
                        range_=params.get("range") or "5d",
                        interval=params.get("interval") or "1d",
                    )
                )
                result = asdict(series)
            result["action"] = action
        except (PriceError, ValueError) as exc:
            return self._failure(str(exc))
        except Exception:
            return self._failure("Macro lookup failed unexpectedly.")
        source = result.get("source") or provider.name
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            success=True,
            metadata={"provider": source, "action": action, "symbol": symbol},
        )

    @staticmethod
    def _failure(message: str) -> ToolResult:
        return ToolResult(tool_name=_TOOL_NAME, content=message, success=False)


__all__ = ["MacroTool"]
