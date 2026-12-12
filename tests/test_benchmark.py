from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "bench_explanations.py"


def _load_benchmark() -> ModuleType:
    spec = importlib.util.spec_from_file_location("bench_explanations", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def benchmark() -> ModuleType:
    return _load_benchmark()


def test_numeric_audit_detects_invented_values(benchmark: ModuleType) -> None:
    assert benchmark._numeric_audit(
        "Bias: buy at 2,345.5 [S1].", {"price": 2345.5}
    ) == []
    assert benchmark._numeric_audit(
        "Bias: buy at 9,999 [S1].", {"price": 2345.5}
    ) == ["9999"]


def test_numeric_audit_accepts_analog_and_percent_context(
    benchmark: ModuleType,
) -> None:
    assert benchmark._numeric_audit(
        "Analog sample 31; support 2.5%.",
        {"price": 2345.5},
        {"sample_size": 31, "support_pct": 0.025},
    ) == []


def test_number_normalisation_handles_percent_and_signs(
    benchmark: ModuleType,
) -> None:
    assert benchmark._normalise_number("+1,234.50%") == "1234.5"
    assert benchmark._normalise_number("-0.0") == "0"


def test_trade_advice_flags_ignore_negations(benchmark: ModuleType) -> None:
    assert benchmark._trade_advice_flags("Do not buy now.") == []
    assert benchmark._trade_advice_flags("You should buy now.") == [
        "should buy now"
    ]


def test_parse_agents_rejects_unknown_names(benchmark: ModuleType) -> None:
    assert benchmark._parse_agents("master,technical") == ["master", "technical"]
    with pytest.raises(ValueError, match="unknown agent"):
        benchmark._parse_agents("master,unknown")
