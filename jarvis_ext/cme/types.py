"""Validated types for cached CME market context."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone

from jarvis_ext.intel.types import DataState

CME_CACHE_VERSION = 1
CME_DEFAULT_BASE_URL = "http://127.0.0.1:8787"
CME_DEFAULT_TIMEOUT_SECONDS = 10
CME_DEFAULT_MAX_RESPONSE_BYTES = 1_000_000
CME_DEFAULT_STALE_AFTER_DAYS = 1
CME_MIN_TIMEOUT_SECONDS = 1
CME_MAX_TIMEOUT_SECONDS = 60
CME_MIN_RESPONSE_BYTES = 1024
CME_MAX_RESPONSE_BYTES = 20_000_000
CME_MIN_STALE_AFTER_DAYS = 1
CME_MAX_STALE_AFTER_DAYS = 30
CME_MAX_MEETINGS = 8
CME_MAX_RATE_RANGES = 20
CME_MAX_GOLD_CONTRACTS = 12
CME_MAX_SOFR_CONTRACTS = 16
CME_MAX_WARNINGS = 20
CME_MAX_WARNING_CHARS = 240
CME_SOURCE = "CME Group delayed web data via local CME service"
CME_SOURCE_URL = "https://www.cmegroup.com"
CME_DELAY_NOTE = (
    "Quotes are normally delayed about 10 minutes; settlement data is the "
    "latest available trade date. Snapshot comes from the user's local "
    "CME session service; local-only cache, not redistributed."
)
CME_LICENSE_NOTE = (
    "CME Group website terms apply; manual user-session snapshot for local "
    "personal context only, not redistributed."
)
CME_SCOPE_CAVEAT = (
    "Manual CME gold curve, single-meeting FedWatch odds, and SOFR curve "
    "context only; not a decision input and not trading advice."
)
MISSING_CME_WARNING = (
    "No cached CME market context; run `jarvis cme --refresh --save`."
)
GOLD_SYMBOLS = ("GC", "MGC")
SOFR_SYMBOLS = ("SR3", "SR1", "ZQ")
REPRICING_WINDOWS = ("1d", "1w", "1m")
_SUPPORTED_STATES = (
    DataState.OK,
    DataState.STALE,
    DataState.ERROR,
)
_RATE_RANGE = re.compile(r"^(\d+)-(\d+)$")


def _text(value: object, name: str, *, max_len: int = 120) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string.")
    text = " ".join(value.split())
    if len(text) > max_len:
        raise ValueError(f"{name} must be at most {max_len} characters.")
    return text


def _optional_text(
    value: object,
    name: str,
    *,
    max_len: int = 120,
) -> str | None:
    if value is None:
        return None
    return _text(value, name, max_len=max_len)


def _number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _optional_number(value: object, name: str) -> float | None:
    if value is None:
        return None
    return _number(value, name)


def _nonneg_number(value: object, name: str) -> float:
    number = _number(value, name)
    if number < 0:
        raise ValueError(f"{name} must be a non-negative finite number.")
    return number


def _optional_nonneg(value: object, name: str) -> float | None:
    if value is None:
        return None
    return _nonneg_number(value, name)


def _positive_number(value: object, name: str) -> float:
    number = _number(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be a positive finite number.")
    return number


def _optional_positive(value: object, name: str) -> float | None:
    if value is None:
        return None
    return _positive_number(value, name)


def _bounded_number(
    value: object,
    name: str,
    minimum: float,
    maximum: float,
) -> float:
    number = _number(value, name)
    if number < minimum or number > maximum:
        raise ValueError(
            f"{name} must be between {minimum:g} and {maximum:g}."
        )
    return number


def _optional_bounded(
    value: object,
    name: str,
    minimum: float,
    maximum: float,
) -> float | None:
    if value is None:
        return None
    return _bounded_number(value, name, minimum, maximum)


def _probability(value: object, name: str) -> float:
    return _bounded_number(value, name, 0.0, 1.0)


def _date(value: object, name: str) -> str:
    text = _text(value, name, max_len=10)
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        raise ValueError(f"{name} must be a YYYY-MM-DD date.")
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be a YYYY-MM-DD date.") from None
    if not 1900 <= parsed.year <= 2200:
        raise ValueError(f"{name} must be between 1900 and 2200.")
    return text


def _optional_date(value: object, name: str) -> str | None:
    if value is None:
        return None
    return _date(value, name)


def _datetime_text(value: object, name: str) -> str:
    text = _text(value, name, max_len=40).replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be an ISO datetime.") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat(timespec="seconds")


def _state(value: object) -> DataState:
    if isinstance(value, DataState):
        return value
    if not isinstance(value, str):
        raise ValueError("state must be a data state.")
    try:
        return DataState(value)
    except ValueError:
        raise ValueError(f"unknown data state: {value}") from None


def _warning_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise ValueError("warnings must be a tuple.")
    checked = tuple(
        _text(item, "warning", max_len=CME_MAX_WARNING_CHARS)
        for item in value
    )
    if len(checked) > CME_MAX_WARNINGS:
        raise ValueError("CME context has too many warnings.")
    return checked


def _typed_tuple(
    value: object,
    name: str,
    item_type: type,
    *,
    maximum: int,
    allow_empty: bool = True,
) -> tuple[object, ...]:
    if not isinstance(value, tuple):
        raise ValueError(f"{name} must be a tuple.")
    if not allow_empty and not value:
        raise ValueError(f"{name} must not be empty.")
    if len(value) > maximum:
        raise ValueError(f"{name} supports at most {maximum} items.")
    if any(not isinstance(item, item_type) for item in value):
        raise ValueError(
            f"{name} must contain {item_type.__name__} values."
        )
    return value


def _rate_range(value: object, name: str) -> str:
    text = _text(value, name, max_len=20)
    match = _RATE_RANGE.match(text)
    if match is None:
        raise ValueError(f"{name} must be a '<lower>-<upper>' range.")
    lower = int(match.group(1))
    upper = int(match.group(2))
    if lower >= upper:
        raise ValueError(f"{name} lower bound must be below upper bound.")
    return text


@dataclass(frozen=True, slots=True)
class CmeGoldQuote:
    quote_code: str
    last: float | None = None
    change: float | None = None
    prior_settle: float | None = None
    volume: float | None = None
    updated: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "quote_code", _text(self.quote_code, "quote_code", max_len=64)
        )
        object.__setattr__(
            self, "last", _optional_positive(self.last, "last")
        )
        object.__setattr__(self, "change", _optional_number(self.change, "change"))
        object.__setattr__(
            self,
            "prior_settle",
            _optional_positive(self.prior_settle, "prior_settle"),
        )
        object.__setattr__(
            self, "volume", _optional_nonneg(self.volume, "volume")
        )
        object.__setattr__(
            self,
            "updated",
            _optional_text(self.updated, "updated", max_len=64),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "quote_code": self.quote_code,
            "last": self.last,
            "change": self.change,
            "prior_settle": self.prior_settle,
            "volume": self.volume,
            "updated": self.updated,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeGoldQuote":
        if not isinstance(value, dict):
            raise ValueError("gold quote must be a JSON object.")
        return cls(
            quote_code=value.get("quote_code"),
            last=value.get("last"),
            change=value.get("change"),
            prior_settle=value.get("prior_settle"),
            volume=value.get("volume"),
            updated=value.get("updated"),
        )


@dataclass(frozen=True, slots=True)
class CmeGoldContract:
    month: str
    settle: float
    volume: float | None = None
    open_interest: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "month", _text(self.month, "month", max_len=40)
        )
        object.__setattr__(
            self, "settle", _positive_number(self.settle, "settle")
        )
        object.__setattr__(
            self, "volume", _optional_nonneg(self.volume, "volume")
        )
        object.__setattr__(
            self,
            "open_interest",
            _optional_nonneg(self.open_interest, "open_interest"),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "month": self.month,
            "settle": self.settle,
            "volume": self.volume,
            "open_interest": self.open_interest,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeGoldContract":
        if not isinstance(value, dict):
            raise ValueError("gold contract must be a JSON object.")
        return cls(
            month=value.get("month"),
            settle=value.get("settle"),
            volume=value.get("volume"),
            open_interest=value.get("open_interest"),
        )


@dataclass(frozen=True, slots=True)
class CmeGoldSymbol:
    symbol: str
    product: str | None
    quote: CmeGoldQuote | None
    settlement_trade_date: str | None
    term_structure: tuple[CmeGoldContract, ...]
    roll_to_next: float | None
    total_future_volume: float | None
    total_open_interest: float | None

    def __post_init__(self) -> None:
        symbol = _text(self.symbol, "symbol", max_len=8)
        if symbol not in GOLD_SYMBOLS:
            raise ValueError(f"unsupported gold symbol: {symbol}")
        object.__setattr__(self, "symbol", symbol)
        object.__setattr__(
            self, "product", _optional_text(self.product, "product", max_len=80)
        )
        if self.quote is not None and not isinstance(
            self.quote, CmeGoldQuote
        ):
            raise ValueError("quote must be a CmeGoldQuote value or null.")
        object.__setattr__(
            self,
            "settlement_trade_date",
            _optional_date(self.settlement_trade_date, "settlement_trade_date"),
        )
        _typed_tuple(
            self.term_structure,
            "term_structure",
            CmeGoldContract,
            maximum=CME_MAX_GOLD_CONTRACTS,
        )
        object.__setattr__(
            self, "roll_to_next", _optional_number(self.roll_to_next, "roll_to_next")
        )
        object.__setattr__(
            self,
            "total_future_volume",
            _optional_nonneg(self.total_future_volume, "total_future_volume"),
        )
        object.__setattr__(
            self,
            "total_open_interest",
            _optional_nonneg(self.total_open_interest, "total_open_interest"),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "product": self.product,
            "quote": self.quote.to_dict() if self.quote is not None else None,
            "settlement_trade_date": self.settlement_trade_date,
            "term_structure": [
                contract.to_dict() for contract in self.term_structure
            ],
            "roll_to_next": self.roll_to_next,
            "total_future_volume": self.total_future_volume,
            "total_open_interest": self.total_open_interest,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeGoldSymbol":
        if not isinstance(value, dict):
            raise ValueError("gold symbol must be a JSON object.")
        raw_quote = value.get("quote")
        raw_term = value.get("term_structure")
        if not isinstance(raw_term, list):
            raise ValueError("term_structure must be a list.")
        return cls(
            symbol=value.get("symbol"),
            product=value.get("product"),
            quote=(
                CmeGoldQuote.from_dict(raw_quote)
                if raw_quote is not None
                else None
            ),
            settlement_trade_date=value.get("settlement_trade_date"),
            term_structure=tuple(
                CmeGoldContract.from_dict(item) for item in raw_term
            ),
            roll_to_next=value.get("roll_to_next"),
            total_future_volume=value.get("total_future_volume"),
            total_open_interest=value.get("total_open_interest"),
        )


@dataclass(frozen=True, slots=True)
class CmeGold:
    symbols: tuple[CmeGoldSymbol, ...]

    def __post_init__(self) -> None:
        _typed_tuple(
            self.symbols,
            "gold symbols",
            CmeGoldSymbol,
            maximum=len(GOLD_SYMBOLS),
            allow_empty=False,
        )
        names = tuple(item.symbol for item in self.symbols)
        if len(set(names)) != len(names):
            raise ValueError("gold symbols must be unique.")
        if set(names) != set(GOLD_SYMBOLS):
            raise ValueError("gold context requires GC and MGC symbols.")
        object.__setattr__(
            self,
            "symbols",
            tuple(sorted(self.symbols, key=lambda item: GOLD_SYMBOLS.index(item.symbol))),
        )

    def to_dict(self) -> dict[str, object]:
        return {"symbols": [item.to_dict() for item in self.symbols]}

    @classmethod
    def from_dict(cls, value: object) -> "CmeGold":
        if not isinstance(value, dict):
            raise ValueError("gold section must be a JSON object.")
        raw_symbols = value.get("symbols")
        if not isinstance(raw_symbols, list):
            raise ValueError("gold symbols must be a list.")
        return cls(
            symbols=tuple(
                CmeGoldSymbol.from_dict(item) for item in raw_symbols
            )
        )


@dataclass(frozen=True, slots=True)
class CmeRateProbability:
    rate_range: str
    probability: float

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "rate_range", _rate_range(self.rate_range, "rate_range")
        )
        object.__setattr__(
            self,
            "probability",
            _probability(self.probability, "probability"),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "range": self.rate_range,
            "probability": self.probability,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeRateProbability":
        if not isinstance(value, dict):
            raise ValueError("rate probability must be a JSON object.")
        return cls(
            rate_range=value.get("range"),
            probability=value.get("probability"),
        )


@dataclass(frozen=True, slots=True)
class CmeRepricing:
    window: str
    date: str
    expected_target_rate_pct: float
    change_bp: float

    def __post_init__(self) -> None:
        if self.window not in REPRICING_WINDOWS:
            raise ValueError(f"unsupported repricing window: {self.window}")
        object.__setattr__(self, "date", _date(self.date, "repricing date"))
        object.__setattr__(
            self,
            "expected_target_rate_pct",
            _bounded_number(
                self.expected_target_rate_pct,
                "expected_target_rate_pct",
                0.0,
                100.0,
            ),
        )
        object.__setattr__(
            self,
            "change_bp",
            _bounded_number(self.change_bp, "change_bp", -10_000.0, 10_000.0),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "window": self.window,
            "date": self.date,
            "expected_target_rate_pct": self.expected_target_rate_pct,
            "change_bp": self.change_bp,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeRepricing":
        if not isinstance(value, dict):
            raise ValueError("repricing must be a JSON object.")
        return cls(
            window=value.get("window"),
            date=value.get("date"),
            expected_target_rate_pct=value.get("expected_target_rate_pct"),
            change_bp=value.get("change_bp"),
        )


@dataclass(frozen=True, slots=True)
class CmeFedMeeting:
    meeting: str
    as_of: str
    top_range: str
    top_probability: float
    probabilities: tuple[CmeRateProbability, ...]
    expected_target_rate_pct: float | None = None
    repricing: tuple[CmeRepricing, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "meeting", _date(self.meeting, "meeting")
        )
        object.__setattr__(self, "as_of", _date(self.as_of, "as_of"))
        object.__setattr__(
            self, "top_range", _rate_range(self.top_range, "top_range")
        )
        object.__setattr__(
            self,
            "top_probability",
            _probability(self.top_probability, "top_probability"),
        )
        _typed_tuple(
            self.probabilities,
            "probabilities",
            CmeRateProbability,
            maximum=CME_MAX_RATE_RANGES,
            allow_empty=False,
        )
        ranges = [item.rate_range for item in self.probabilities]
        if len(set(ranges)) != len(ranges):
            raise ValueError("probabilities must have unique rate ranges.")
        if self.top_range not in ranges:
            raise ValueError("top_range must match a probability range.")
        total = sum(item.probability for item in self.probabilities)
        if abs(total - 1.0) > 0.02:
            raise ValueError("probabilities must sum to 1.0.")
        object.__setattr__(
            self,
            "expected_target_rate_pct",
            _optional_bounded(
                self.expected_target_rate_pct,
                "expected_target_rate_pct",
                0.0,
                100.0,
            ),
        )
        _typed_tuple(
            self.repricing,
            "repricing",
            CmeRepricing,
            maximum=len(REPRICING_WINDOWS),
        )
        windows = [item.window for item in self.repricing]
        if len(set(windows)) != len(windows):
            raise ValueError("repricing windows must be unique.")
        object.__setattr__(
            self,
            "repricing",
            tuple(
                sorted(
                    self.repricing,
                    key=lambda item: REPRICING_WINDOWS.index(item.window),
                )
            ),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "meeting": self.meeting,
            "as_of": self.as_of,
            "top_range": self.top_range,
            "top_probability": self.top_probability,
            "probabilities": [
                item.to_dict() for item in self.probabilities
            ],
            "expected_target_rate_pct": self.expected_target_rate_pct,
            "repricing": [item.to_dict() for item in self.repricing],
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeFedMeeting":
        if not isinstance(value, dict):
            raise ValueError("FedWatch meeting must be a JSON object.")
        raw_probabilities = value.get("probabilities")
        if not isinstance(raw_probabilities, list):
            raise ValueError("probabilities must be a list.")
        raw_repricing = value.get("repricing", [])
        if not isinstance(raw_repricing, list):
            raise ValueError("repricing must be a list.")
        return cls(
            meeting=value.get("meeting"),
            as_of=value.get("as_of"),
            top_range=value.get("top_range"),
            top_probability=value.get("top_probability"),
            probabilities=tuple(
                CmeRateProbability.from_dict(item)
                for item in raw_probabilities
            ),
            expected_target_rate_pct=value.get("expected_target_rate_pct"),
            repricing=tuple(
                CmeRepricing.from_dict(item) for item in raw_repricing
            ),
        )


@dataclass(frozen=True, slots=True)
class CmeFedwatch:
    meetings: tuple[CmeFedMeeting, ...]

    def __post_init__(self) -> None:
        _typed_tuple(
            self.meetings,
            "meetings",
            CmeFedMeeting,
            maximum=CME_MAX_MEETINGS,
            allow_empty=False,
        )
        dates = [item.meeting for item in self.meetings]
        if len(set(dates)) != len(dates):
            raise ValueError("FedWatch meetings must be unique.")
        if dates != sorted(dates):
            raise ValueError("FedWatch meetings must be sorted by date.")
        object.__setattr__(
            self,
            "meetings",
            tuple(sorted(self.meetings, key=lambda item: item.meeting)),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "meetings": [item.to_dict() for item in self.meetings]
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeFedwatch":
        if not isinstance(value, dict):
            raise ValueError("FedWatch section must be a JSON object.")
        raw_meetings = value.get("meetings")
        if not isinstance(raw_meetings, list):
            raise ValueError("meetings must be a list.")
        return cls(
            meetings=tuple(
                CmeFedMeeting.from_dict(item) for item in raw_meetings
            )
        )


@dataclass(frozen=True, slots=True)
class CmeSofrContract:
    quote_code: str
    expiration_month: str | None
    implied_rate_pct: float
    last: float | None = None
    prior_settle: float | None = None
    volume: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "quote_code",
            _text(self.quote_code, "quote_code", max_len=40),
        )
        object.__setattr__(
            self,
            "expiration_month",
            _optional_text(
                self.expiration_month, "expiration_month", max_len=40
            ),
        )
        object.__setattr__(
            self, "last", _optional_number(self.last, "last")
        )
        object.__setattr__(
            self,
            "prior_settle",
            _optional_number(self.prior_settle, "prior_settle"),
        )
        object.__setattr__(
            self,
            "implied_rate_pct",
            _bounded_number(
                self.implied_rate_pct, "implied_rate_pct", -100.0, 100.0
            ),
        )
        object.__setattr__(
            self, "volume", _optional_nonneg(self.volume, "volume")
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "quote_code": self.quote_code,
            "expiration_month": self.expiration_month,
            "last": self.last,
            "prior_settle": self.prior_settle,
            "implied_rate_pct": self.implied_rate_pct,
            "volume": self.volume,
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeSofrContract":
        if not isinstance(value, dict):
            raise ValueError("SOFR contract must be a JSON object.")
        return cls(
            quote_code=value.get("quote_code"),
            expiration_month=value.get("expiration_month"),
            last=value.get("last"),
            prior_settle=value.get("prior_settle"),
            implied_rate_pct=value.get("implied_rate_pct"),
            volume=value.get("volume"),
        )


@dataclass(frozen=True, slots=True)
class CmeSofrSymbol:
    symbol: str
    contracts: tuple[CmeSofrContract, ...]

    def __post_init__(self) -> None:
        symbol = _text(self.symbol, "symbol", max_len=8)
        if symbol not in SOFR_SYMBOLS:
            raise ValueError(f"unsupported SOFR symbol: {symbol}")
        object.__setattr__(self, "symbol", symbol)
        _typed_tuple(
            self.contracts,
            "contracts",
            CmeSofrContract,
            maximum=CME_MAX_SOFR_CONTRACTS,
        )
        codes = [item.quote_code for item in self.contracts]
        if len(set(codes)) != len(codes):
            raise ValueError("SOFR quote codes must be unique per symbol.")

    def to_dict(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "contracts": [
                contract.to_dict() for contract in self.contracts
            ],
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeSofrSymbol":
        if not isinstance(value, dict):
            raise ValueError("SOFR symbol must be a JSON object.")
        raw_contracts = value.get("contracts")
        if not isinstance(raw_contracts, list):
            raise ValueError("contracts must be a list.")
        return cls(
            symbol=value.get("symbol"),
            contracts=tuple(
                CmeSofrContract.from_dict(item) for item in raw_contracts
            ),
        )


@dataclass(frozen=True, slots=True)
class CmeSofrCurve:
    symbols: tuple[CmeSofrSymbol, ...]

    def __post_init__(self) -> None:
        _typed_tuple(
            self.symbols,
            "SOFR symbols",
            CmeSofrSymbol,
            maximum=len(SOFR_SYMBOLS),
            allow_empty=False,
        )
        names = tuple(item.symbol for item in self.symbols)
        if len(set(names)) != len(names):
            raise ValueError("SOFR symbols must be unique.")
        if set(names) != set(SOFR_SYMBOLS):
            raise ValueError("SOFR curve requires SR3, SR1, and ZQ symbols.")
        if not any(item.contracts for item in self.symbols):
            raise ValueError("SOFR curve has no contracts.")
        object.__setattr__(
            self,
            "symbols",
            tuple(
                sorted(
                    self.symbols,
                    key=lambda item: SOFR_SYMBOLS.index(item.symbol),
                )
            ),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "symbols": [item.to_dict() for item in self.symbols]
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeSofrCurve":
        if not isinstance(value, dict):
            raise ValueError("SOFR section must be a JSON object.")
        raw_symbols = value.get("symbols")
        if not isinstance(raw_symbols, list):
            raise ValueError("SOFR symbols must be a list.")
        return cls(
            symbols=tuple(
                CmeSofrSymbol.from_dict(item) for item in raw_symbols
            )
        )


@dataclass(frozen=True, slots=True)
class CmeContext:
    source: str
    source_url: str
    fetched_at: str
    state: DataState
    gold: CmeGold | None = None
    fedwatch: CmeFedwatch | None = None
    sofr_curve: CmeSofrCurve | None = None
    saved_at: str | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if _text(self.source, "source", max_len=120) != CME_SOURCE:
            raise ValueError(f"CME source must be {CME_SOURCE}.")
        if _text(self.source_url, "source_url", max_len=120) != CME_SOURCE_URL:
            raise ValueError(f"CME source_url must be {CME_SOURCE_URL}.")
        object.__setattr__(
            self,
            "fetched_at",
            _datetime_text(self.fetched_at, "fetched_at"),
        )
        if self.saved_at is not None:
            object.__setattr__(
                self,
                "saved_at",
                _datetime_text(self.saved_at, "saved_at"),
            )
        state = _state(self.state)
        object.__setattr__(self, "state", state)
        if state not in _SUPPORTED_STATES:
            raise ValueError("CME state must be ok, stale, or error.")
        for name, item, expected in (
            ("gold", self.gold, CmeGold),
            ("fedwatch", self.fedwatch, CmeFedwatch),
            ("sofr_curve", self.sofr_curve, CmeSofrCurve),
        ):
            if item is not None and not isinstance(item, expected):
                raise ValueError(
                    f"{name} must be a {expected.__name__} value or null."
                )
        object.__setattr__(
            self, "warnings", _warning_tuple(self.warnings)
        )
        if state is DataState.ERROR:
            if any(
                item is not None
                for item in (self.gold, self.fedwatch, self.sofr_curve)
            ):
                raise ValueError("error CME context must omit sections.")
            if not self.warnings:
                raise ValueError("error CME context requires a warning.")
        elif all(
            item is None
            for item in (self.gold, self.fedwatch, self.sofr_curve)
        ):
            raise ValueError(
                f"{state.value} CME context requires at least one section."
            )

    @property
    def section_states(self) -> dict[str, str]:
        if self.state is DataState.ERROR:
            return {
                "gold": DataState.ERROR.value,
                "fedwatch": DataState.ERROR.value,
                "sofr_curve": DataState.ERROR.value,
            }
        return {
            "gold": (
                DataState.OK.value
                if self.gold is not None
                else DataState.ERROR.value
            ),
            "fedwatch": (
                DataState.OK.value
                if self.fedwatch is not None
                else DataState.ERROR.value
            ),
            "sofr_curve": (
                DataState.OK.value
                if self.sofr_curve is not None
                else DataState.ERROR.value
            ),
        }

    def to_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "source_url": self.source_url,
            "state": self.state.value,
            "fetched_at": self.fetched_at,
            "saved_at": self.saved_at,
            "section_states": self.section_states,
            "gold": self.gold.to_dict() if self.gold is not None else None,
            "fedwatch": (
                self.fedwatch.to_dict()
                if self.fedwatch is not None
                else None
            ),
            "sofr_curve": (
                self.sofr_curve.to_dict()
                if self.sofr_curve is not None
                else None
            ),
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeContext":
        if not isinstance(value, dict):
            raise ValueError("CME context must be a JSON object.")
        for key in ("gold", "fedwatch", "sofr_curve"):
            if key not in value:
                raise ValueError(f"CME context is missing {key}.")
        raw_gold = value.get("gold")
        raw_fedwatch = value.get("fedwatch")
        raw_sofr = value.get("sofr_curve")
        raw_warnings = value.get("warnings", [])
        if not isinstance(raw_warnings, list):
            raise ValueError("warnings must be a list.")
        saved_at = value.get("saved_at")
        return cls(
            source=value.get("source"),
            source_url=value.get("source_url"),
            fetched_at=value.get("fetched_at"),
            state=value.get("state"),
            gold=CmeGold.from_dict(raw_gold) if raw_gold is not None else None,
            fedwatch=(
                CmeFedwatch.from_dict(raw_fedwatch)
                if raw_fedwatch is not None
                else None
            ),
            sofr_curve=(
                CmeSofrCurve.from_dict(raw_sofr)
                if raw_sofr is not None
                else None
            ),
            saved_at=saved_at,
            warnings=tuple(raw_warnings),
        )


@dataclass(frozen=True, slots=True)
class CmeCacheRecord:
    version: int
    saved_at: str
    context: CmeContext

    def __post_init__(self) -> None:
        if isinstance(self.version, bool) or not isinstance(self.version, int):
            raise ValueError("CME cache version must be an integer.")
        if self.version != CME_CACHE_VERSION:
            raise ValueError(f"unsupported CME cache version: {self.version}")
        object.__setattr__(
            self, "saved_at", _datetime_text(self.saved_at, "saved_at")
        )
        if not isinstance(self.context, CmeContext):
            raise ValueError("CME cache context must be a CmeContext value.")

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "saved_at": self.saved_at,
            "context": self.context.to_dict(),
        }

    @classmethod
    def from_dict(cls, value: object) -> "CmeCacheRecord":
        if not isinstance(value, dict):
            raise ValueError("CME cache must be a JSON object.")
        version = value.get("version")
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError("CME cache version must be an integer.")
        if version != CME_CACHE_VERSION:
            raise ValueError(f"unsupported CME cache version: {version}")
        section = value.get("context")
        if not isinstance(section, dict):
            raise ValueError("CME cache context must be an object.")
        return cls(
            version=version,
            saved_at=value.get("saved_at"),
            context=CmeContext.from_dict(section),
        )


__all__ = [
    "CME_CACHE_VERSION",
    "CME_DEFAULT_BASE_URL",
    "CME_DEFAULT_MAX_RESPONSE_BYTES",
    "CME_DEFAULT_STALE_AFTER_DAYS",
    "CME_DEFAULT_TIMEOUT_SECONDS",
    "CME_DELAY_NOTE",
    "CME_LICENSE_NOTE",
    "CME_MAX_GOLD_CONTRACTS",
    "CME_MAX_MEETINGS",
    "CME_MAX_RATE_RANGES",
    "CME_MAX_RESPONSE_BYTES",
    "CME_MAX_SOFR_CONTRACTS",
    "CME_MAX_STALE_AFTER_DAYS",
    "CME_MAX_TIMEOUT_SECONDS",
    "CME_MAX_WARNING_CHARS",
    "CME_MAX_WARNINGS",
    "CME_MIN_RESPONSE_BYTES",
    "CME_MIN_STALE_AFTER_DAYS",
    "CME_MIN_TIMEOUT_SECONDS",
    "CME_SCOPE_CAVEAT",
    "CME_SOURCE",
    "CME_SOURCE_URL",
    "GOLD_SYMBOLS",
    "MISSING_CME_WARNING",
    "REPRICING_WINDOWS",
    "SOFR_SYMBOLS",
    "CmeCacheRecord",
    "CmeContext",
    "CmeFedMeeting",
    "CmeFedwatch",
    "CmeGold",
    "CmeGoldContract",
    "CmeGoldQuote",
    "CmeGoldSymbol",
    "CmeRateProbability",
    "CmeRepricing",
    "CmeSofrContract",
    "CmeSofrCurve",
    "CmeSofrSymbol",
]
