"""Deterministic technical-analysis tool backed by the price adapter."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools import BaseTool, ToolSpec

from jarvis_ext.data import get_price_provider
from jarvis_ext.data.price import (
    DEFAULT_INTERVAL,
    PriceError,
    PriceProvider,
    normalize_symbol,
    validate_interval,
    validate_outputsize,
    validate_series,
)
from jarvis_ext.ta import (
    TAParameters,
    TAError,
    analyze,
    resolve_ta_parameters,
)

_TOOL_NAME = "technical_analysis"
_ACTIONS = ("analyze",)
_DEFAULT_OUTPUTSIZE = 250


@ToolRegistry.register(_TOOL_NAME)
class TechnicalAnalysisTool(BaseTool):
    """Compute deterministic indicators and a regime summary from OHLC bars."""

    tool_id = _TOOL_NAME
    is_local = False

    def __init__(
        self,
        *,
        provider: PriceProvider | None = None,
        params: TAParameters | None = None,
    ) -> None:
        self._provider = provider
        self._params = params

    def _get_provider(self) -> PriceProvider:
        if self._provider is None:
            self._provider = get_price_provider()
        return self._provider

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=_TOOL_NAME,
            description=(
                "Compute deterministic technical indicators, market structure, "
                "support/resistance, breakout state, volatility and a regime "
                "summary from an OHLC series. Returns evidence, not a trade "
                "signal. Uses the configured price provider; 250 bars are "
                "recommended for a full EMA200 read."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": list(_ACTIONS),
                        "description": "Which analysis to run.",
                    },
                    "symbol": {
                        "type": "string",
                        "description": "Symbol such as XAU/USD, XAUUSD or GOLD.",
                    },
                    "interval": {
                        "type": "string",
                        "description": "Bar interval (default 1day).",
                    },
                    "outputsize": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 5000,
                        "description": "Number of bars to analyze (default 250).",
                    },
                },
                "required": ["action", "symbol"],
                "additionalProperties": False,
            },
            category="finance",
            latency_estimate=1.5,
            timeout_seconds=30.0,
            required_capabilities=["network:fetch"],
            metadata={"provider": "price_adapter", "engine": "deterministic_ta"},
        )

    def execute(self, **params: Any) -> ToolResult:
        action = params.get("action")
        if action not in _ACTIONS:
            return self._failure(f"action must be one of: {', '.join(_ACTIONS)}.")
        try:
            symbol = normalize_symbol(params.get("symbol"))
            interval = validate_interval(params.get("interval") or DEFAULT_INTERVAL)
            outputsize = validate_outputsize(
                params.get("outputsize")
                if params.get("outputsize") is not None
                else _DEFAULT_OUTPUTSIZE
            )
            provider = self._get_provider()
            series = validate_series(
                provider.time_series(
                    symbol, interval=interval, outputsize=outputsize
                )
            )
            ta_params = self._params or resolve_ta_parameters(series.interval)
            analysis = analyze(series, ta_params)
            result = asdict(analysis)
            result["action"] = action
        except (TAError, PriceError, ValueError) as exc:
            return self._failure(str(exc))
        except Exception:
            return self._failure("Technical analysis failed unexpectedly.")
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            success=True,
            metadata={
                "provider": provider.name,
                "action": action,
                "symbol": symbol,
                "interval": interval,
                "bar_count": analysis.data_quality.bar_count,
                "regime": analysis.regime,
            },
        )

    @staticmethod
    def _failure(message: str) -> ToolResult:
        return ToolResult(tool_name=_TOOL_NAME, content=message, success=False)


__all__ = ["TechnicalAnalysisTool"]
