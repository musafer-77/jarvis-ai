from __future__ import annotations

import importlib.util
import json

import pytest

from jarvis_ext.__main__ import main
from jarvis_ext.data import get_macro_provider
from jarvis_ext.data.macro import (
    FallbackMacroProvider,
    RoutedMacroProvider,
    normalize_macro,
)
from jarvis_ext.data.price import PriceBar, PriceError, PriceQuote, PriceSeries
from jarvis_ext.tools.macro import MacroTool


class _StubProvider:
    def __init__(self, name: str, *, fail: bool = False) -> None:
        self.name = name
        self._fail = fail
        self.calls: list[tuple[str, str]] = []
        self.close_calls = 0

    def quote(self, key: str) -> PriceQuote:
        self.calls.append(("quote", key))
        if self._fail:
            raise PriceError(f"{self.name} is down")
        return PriceQuote(
            symbol=key,
            price=1.0,
            source=self.name,
            fetched_at="2026-12-19T00:00:00Z",
        )

    def time_series(
        self, key: str, *, range_: str = "5d", interval: str = "1d"
    ) -> PriceSeries:
        self.calls.append(("series", key))
        if self._fail:
            raise PriceError(f"{self.name} is down")
        return PriceSeries(
            symbol=key,
            interval=interval,
            source=self.name,
            fetched_at="2026-12-19T00:00:00Z",
            bars=(
                PriceBar(
                    datetime="2026-12-18",
                    open=1.0,
                    high=1.0,
                    low=1.0,
                    close=1.0,
                ),
            ),
        )

    def health(self) -> bool:
        return not self._fail

    def close(self) -> None:
        self.close_calls += 1


def _install_routes(monkeypatch, **providers):
    targets = {
        "h15": "jarvis_ext.data.h15.FedH15MacroProvider",
        "treasury": "jarvis_ext.data.treasury.TreasuryMacroProvider",
        "eia": "jarvis_ext.data.eia.EiaMacroProvider",
        "yahoo": "jarvis_ext.data.macro.YahooMacroProvider",
    }
    for key, target in targets.items():
        provider = providers[key]
        monkeypatch.setattr(target, lambda provider=provider: provider)


def test_get_macro_provider_routes_official_symbols(monkeypatch) -> None:
    h15 = _StubProvider("fed_h15_macro")
    treasury = _StubProvider("treasury_macro")
    eia = _StubProvider("eia_macro")
    yahoo = _StubProvider("yahoo_macro")
    _install_routes(
        monkeypatch, h15=h15, treasury=treasury, eia=eia, yahoo=yahoo
    )

    provider = get_macro_provider()
    assert isinstance(provider, RoutedMacroProvider)
    assert provider.quote("dxy").source == "yahoo_macro"
    assert provider.quote("US10Y").source == "fed_h15_macro"
    assert provider.quote("US2Y").source == "fed_h15_macro"
    assert provider.quote("OIL").source == "eia_macro"
    assert yahoo.calls == [("quote", "DXY")]
    assert h15.calls == [("quote", "US10Y"), ("quote", "US2Y")]
    assert treasury.calls == []
    assert eia.calls == [("quote", "OIL")]
    with pytest.raises(ValueError):
        provider.quote("SPX")
    with pytest.raises(ValueError):
        provider.quote("SP500")

    provider.close()
    assert h15.close_calls == 1
    assert treasury.close_calls == 1
    assert eia.close_calls == 1
    assert yahoo.close_calls == 1


def test_yield_fallback_uses_treasury_never_yahoo(monkeypatch) -> None:
    h15 = _StubProvider("fed_h15_macro", fail=True)
    treasury = _StubProvider("treasury_macro")
    eia = _StubProvider("eia_macro")
    yahoo = _StubProvider("yahoo_macro")
    _install_routes(
        monkeypatch, h15=h15, treasury=treasury, eia=eia, yahoo=yahoo
    )

    provider = get_macro_provider()
    assert provider.quote("US10Y").source == "treasury_macro"
    assert provider.time_series("US10Y").source == "treasury_macro"
    assert h15.calls == [("quote", "US10Y"), ("series", "US10Y")]
    assert treasury.calls == [("quote", "US10Y"), ("series", "US10Y")]
    assert yahoo.calls == []
    provider.close()
    assert h15.close_calls == 1
    assert treasury.close_calls == 1
    assert yahoo.close_calls == 1


def test_fallback_provider_uses_secondary_on_price_error() -> None:
    primary = _StubProvider("primary", fail=True)
    fallback = _StubProvider("fallback")
    provider = FallbackMacroProvider(primary, fallback)

    assert provider.quote("US10Y").source == "fallback"
    assert provider.time_series("US10Y").source == "fallback"
    assert provider.health() is True
    provider.close()
    assert primary.close_calls == 1
    assert fallback.close_calls == 1


def test_removed_symbols_and_fred_module_are_gone() -> None:
    for symbol in (
        "SPX",
        "SP500",
        "S&P500",
        "^GSPC",
        "DGS2",
        "DGS5",
        "DGS10",
        "DGS30",
        "DTB3",
        "DCOILWTICO",
        "^TNX",
        "2YY=F",
    ):
        with pytest.raises(ValueError):
            normalize_macro(symbol)
    assert importlib.util.find_spec("jarvis_ext.data.fred") is None


class _NegativeProvider(_StubProvider):
    def __init__(self) -> None:
        super().__init__("fake")

    def quote(self, key: str) -> PriceQuote:
        return PriceQuote(
            symbol=key,
            price=-0.1,
            source=self.name,
            fetched_at="2026-12-02T00:00:00Z",
        )


def test_macro_tool_accepts_negative_values() -> None:
    tool = MacroTool(provider=_NegativeProvider())
    result = tool.execute(action="quote", symbol="US10Y")

    assert result.success is True
    payload = json.loads(result.content)
    assert payload["price"] == -0.1
    assert result.metadata["provider"] == "fake"


def test_macro_cli_accepts_negative_values(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        "jarvis_ext.data.get_macro_provider", lambda: _NegativeProvider()
    )
    code = main(["macro", "US10Y", "--action", "quote"])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["price"] == -0.1
