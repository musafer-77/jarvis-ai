"""Market price tool backed by the provider-neutral price adapter."""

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
    DEFAULT_OUTPUTSIZE,
    PriceError,
    PriceProvider,
    normalize_symbol,
    utc_now,
    validate_interval,
    validate_outputsize,
    validate_price,
    validate_quote,
    validate_series,
)

_TOOL_NAME = "market_price"
_ACTIONS = ("price", "quote", "time_series")


@ToolRegistry.register(_TOOL_NAME)
class MarketPriceTool(BaseTool):
    """Look up spot prices and OHLC time series for FX, metals and symbols."""

    tool_id = _TOOL_NAME
    is_local = False

    def __init__(self, *, provider: PriceProvider | None = None) -> None:
        self._provider = provider

    def _get_provider(self) -> PriceProvider:
        if self._provider is None:
            self._provider = get_price_provider()
        return self._provider

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=_TOOL_NAME,
            description=(
                "Look up a market price, a quote, or an OHLC time series for "
                "FX pairs and metals such as XAU/USD, plus other Twelve Data "
                "symbols. Data comes from Twelve Data and is subject to its "
                "free-plan limits."
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": list(_ACTIONS),
                        "description": "Which lookup to run.",
                    },
                    "symbol": {
                        "type": "string",
                        "description": "Symbol such as XAU/USD, XAUUSD or GOLD.",
                    },
                    "interval": {
                        "type": "string",
                        "description": "Bar interval for time_series (default 1day).",
                    },
                    "outputsize": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 5000,
                        "description": "Number of bars for time_series (default 30).",
                    },
                },
                "required": ["action", "symbol"],
                "additionalProperties": False,
            },
            category="finance",
            latency_estimate=1.0,
            timeout_seconds=30.0,
            required_capabilities=["network:fetch"],
            metadata={
                "provider": "price_adapter",
                "api_key_env": "TWELVE_DATA_API_KEY",
            },
        )

    def execute(self, **params: Any) -> ToolResult:
        action = params.get("action")
        if action not in _ACTIONS:
            return self._failure(f"action must be one of: {', '.join(_ACTIONS)}.")
        try:
            symbol = normalize_symbol(params.get("symbol"))
            provider = self._get_provider()
            if action == "price":
                result = {
                    "symbol": symbol,
                    "action": action,
                    "price": validate_price(
                        provider.price(symbol), label=f"price for {symbol}"
                    ),
                    "source": provider.name,
                    "fetched_at": utc_now(),
                }
            elif action == "quote":
                result = asdict(validate_quote(provider.quote(symbol)))
                result["action"] = action
            else:
                interval = validate_interval(
                    params.get("interval") or DEFAULT_INTERVAL
                )
                outputsize = validate_outputsize(
                    params.get("outputsize")
                    if params.get("outputsize") is not None
                    else DEFAULT_OUTPUTSIZE
                )
                series = validate_series(
                    provider.time_series(
                        symbol, interval=interval, outputsize=outputsize
                    )
                )
                result = asdict(series)
                result["action"] = action
        except (PriceError, ValueError) as exc:
            return self._failure(str(exc))
        except Exception:
            return self._failure("Price lookup failed unexpectedly.")
        return ToolResult(
            tool_name=_TOOL_NAME,
            content=json.dumps(result, ensure_ascii=False, separators=(",", ":")),
            success=True,
            metadata={"provider": provider.name, "action": action},
        )

    @staticmethod
    def _failure(message: str) -> ToolResult:
        return ToolResult(tool_name=_TOOL_NAME, content=message, success=False)


__all__ = ["MarketPriceTool"]
