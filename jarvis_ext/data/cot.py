"""Official CFTC Commitments of Traders adapter for gold futures."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Protocol

import httpx

COT_DATASET_URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
COT_SOURCE = "CFTC Legacy Futures Only"
COT_SOURCE_URL = "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm"
COT_GOLD_CODE = "088691"
COT_GOLD_MARKET = "GOLD - COMMODITY EXCHANGE INC."
_USER_AGENT = "JARVIS/0.1 (local research)"
_MAX_WEEKS = 52


class CotError(RuntimeError):
    """A CFTC Commitments of Traders provider error."""


@dataclass(frozen=True, slots=True)
class CotReport:
    report_date: date
    contract_code: str
    market: str
    open_interest: int
    noncommercial_long: int
    noncommercial_short: int
    noncommercial_spread: int
    commercial_long: int
    commercial_short: int
    nonreportable_long: int
    nonreportable_short: int

    def __post_init__(self) -> None:
        if not isinstance(self.report_date, date):
            raise ValueError("COT report_date must be a date.")
        for name in ("contract_code", "market"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"COT {name} must be a non-empty string.")
        for name in (
            "open_interest",
            "noncommercial_long",
            "noncommercial_short",
            "noncommercial_spread",
            "commercial_long",
            "commercial_short",
            "nonreportable_long",
            "nonreportable_short",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"COT {name} must be an integer.")
            if name == "open_interest":
                if value <= 0:
                    raise ValueError("COT open_interest must be positive.")
            elif value < 0:
                raise ValueError(f"COT {name} must not be negative.")

    @property
    def noncommercial_net(self) -> int:
        return self.noncommercial_long - self.noncommercial_short

    @property
    def commercial_net(self) -> int:
        return self.commercial_long - self.commercial_short

    @property
    def nonreportable_net(self) -> int:
        return self.nonreportable_long - self.nonreportable_short

    @property
    def noncommercial_net_pct_open_interest(self) -> float:
        return round(self.noncommercial_net / self.open_interest * 100.0, 4)


@dataclass(frozen=True, slots=True)
class CotResult:
    reports: tuple[CotReport, ...]
    provider: str = "cftc"
    source: str = COT_SOURCE
    source_url: str = COT_SOURCE_URL
    fetched_at: str = ""
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.reports, tuple):
            raise ValueError("COT reports must be a tuple.")
        if any(not isinstance(report, CotReport) for report in self.reports):
            raise ValueError("COT reports must contain CotReport values.")
        for name in ("provider", "source", "source_url"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"COT {name} must be a non-empty string.")
        if not isinstance(self.warnings, tuple):
            raise ValueError("COT warnings must be a tuple.")
        if self.fetched_at:
            _parse_datetime(self.fetched_at)


class CotProvider(Protocol):
    name: str

    def fetch(self, *, weeks: int = 12) -> CotResult: ...

    def health(self) -> bool: ...


class CftcCotProvider:
    """Fetch official gold COT rows from the CFTC Socrata API."""

    name = "cftc"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url="https://publicreporting.cftc.gov",
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "CftcCotProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def fetch(self, *, weeks: int = 12) -> CotResult:
        limit = _bounded_weeks(weeks)
        params = {
            "$limit": str(limit),
            "$order": "report_date_as_yyyy_mm_dd DESC",
            "$where": (
                f"cftc_contract_market_code='{COT_GOLD_CODE}' "
                "AND futonly_or_combined='FutOnly'"
            ),
        }
        try:
            response = self._client.get("/resource/6dca-aqww.json", params=params)
        except httpx.TimeoutException:
            raise CotError("CFTC did not answer in time.") from None
        except httpx.HTTPError:
            raise CotError("CFTC could not be reached.") from None
        if response.status_code != 200:
            raise CotError(f"CFTC returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError:
            raise CotError("CFTC returned a non-JSON response.") from None
        if not isinstance(payload, list):
            raise CotError("CFTC returned an unexpected response shape.")

        reports: list[CotReport] = []
        seen: set[date] = set()
        skipped = 0
        for row in payload:
            report = _parse_row(row)
            if report is None:
                skipped += 1
                continue
            if report.report_date in seen:
                continue
            seen.add(report.report_date)
            reports.append(report)
        if not reports:
            raise CotError("CFTC returned no usable gold COT reports.")
        reports.sort(key=lambda item: item.report_date, reverse=True)
        reports = reports[:limit]
        warnings: list[str] = []
        if skipped:
            warnings.append(f"Ignored {skipped} malformed CFTC report row(s).")
        return CotResult(
            reports=tuple(reports),
            provider=self.name,
            fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            warnings=tuple(warnings),
        )

    def health(self) -> bool:
        try:
            self.fetch(weeks=1)
        except CotError:
            return False
        return True


def _parse_row(row: Any) -> CotReport | None:
    if not isinstance(row, dict):
        return None
    if str(row.get("cftc_contract_market_code") or "") != COT_GOLD_CODE:
        return None
    report_date = _date(row.get("report_date_as_yyyy_mm_dd"))
    if report_date is None:
        return None
    values = {}
    for name, field in (
        ("open_interest", "open_interest_all"),
        ("noncommercial_long", "noncomm_positions_long_all"),
        ("noncommercial_short", "noncomm_positions_short_all"),
        ("noncommercial_spread", "noncomm_postions_spread_all"),
        ("commercial_long", "comm_positions_long_all"),
        ("commercial_short", "comm_positions_short_all"),
        ("nonreportable_long", "nonrept_positions_long_all"),
        ("nonreportable_short", "nonrept_positions_short_all"),
    ):
        value = _integer(row.get(field))
        if value is None:
            return None
        values[name] = value
    market = str(row.get("market_and_exchange_names") or COT_GOLD_MARKET).strip()
    try:
        return CotReport(
            report_date=report_date,
            contract_code=COT_GOLD_CODE,
            market=market,
            **values,
        )
    except (TypeError, ValueError):
        return None


def _date(value: object) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def _integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            return None
        return int(value)
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if not text:
            return None
        try:
            return int(text)
        except ValueError:
            try:
                number = float(text)
            except ValueError:
                return None
            if number != number or number in (float("inf"), float("-inf")):
                return None
            return int(number)
    return None


def _parse_datetime(value: str) -> datetime:
    text = value.strip().replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _bounded_weeks(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("weeks must be an integer.")
    if not 1 <= value <= _MAX_WEEKS:
        raise ValueError(f"weeks must be between 1 and {_MAX_WEEKS}.")
    return value


__all__ = [
    "COT_DATASET_URL",
    "COT_GOLD_CODE",
    "COT_GOLD_MARKET",
    "COT_SOURCE",
    "COT_SOURCE_URL",
    "CftcCotProvider",
    "CotError",
    "CotProvider",
    "CotReport",
    "CotResult",
]
