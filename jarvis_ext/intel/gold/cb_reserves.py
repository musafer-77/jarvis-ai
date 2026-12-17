"""IMF IRFCL central-bank gold reserves provider and parser."""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Protocol

import httpx

from jarvis_ext.intel.errors import IntelProviderError
from jarvis_ext.intel.types import (
    CB_RESERVES_INDICATOR,
    CB_RESERVES_METHODOLOGY_VERSION,
    IMF_IRFCL_SOURCE,
    IMF_IRFCL_SOURCE_URL,
    IMF_VALUATION_CAVEAT,
    CbHolder,
    CbMover,
    CbReserves,
    DataState,
    month_end,
    shift_month,
)
from jarvis_ext.security.redaction import redact_text

IMF_IRFCL_BASE_URL = "https://api.imf.org"
IRFCL_DATA_PATH = "/external/sdmx/3.0/data/dataflow/IMF.STA/IRFCL/+"
GOLD_USD_INDICATOR = "IRFCLDT1_IRFCL56_USD"
TOTAL_RESERVES_USD_INDICATOR = "IRFCLDT1_IRFCL65_USD"
IRFCL_SECTOR = "S1XS1311"
TROY_OUNCES_PER_TONNE = 32150.7466
MAX_PLAUSIBLE_HOLDER_TONNES = 10_000.0
MAX_PLAUSIBLE_HOLDER_OUNCES = (
    MAX_PLAUSIBLE_HOLDER_TONNES * TROY_OUNCES_PER_TONNE
)
TOP_LIMIT = 10
QUERY_MONTH_LOOKBACK = 15
MOVER_MAX_LAG_MONTHS = 2
MIN_HISTORY_MONTHS = 12
STALE_WARNING_PREFIX = "Latest IMF IRFCL month "
EXCLUDED_AREA_CODES = frozenset({"EZB", "WBG"})
_KNOWN_INDICATORS = frozenset(
    {
        CB_RESERVES_INDICATOR,
        GOLD_USD_INDICATOR,
        TOTAL_RESERVES_USD_INDICATOR,
    }
)
_ISO3_RE = re.compile(r"^[A-Z]{3}$")
_PERIOD_RE = re.compile(r"^(\d{4})-(?:M)?(0[1-9]|1[0-2])$")
_USER_AGENT = "JARVIS/0.1 (local read-only gold context)"

COUNTRY_NAMES: dict[str, str] = {
    "AGO": "Angola",
    "ALB": "Albania",
    "ARG": "Argentina",
    "ARM": "Armenia",
    "AUS": "Australia",
    "AUT": "Austria",
    "BEL": "Belgium",
    "BGR": "Bulgaria",
    "BLR": "Belarus",
    "BOL": "Bolivia",
    "BRA": "Brazil",
    "CAN": "Canada",
    "CHE": "Switzerland",
    "CHL": "Chile",
    "CHN": "China",
    "COL": "Colombia",
    "CRI": "Costa Rica",
    "CYP": "Cyprus",
    "CZE": "Czechia",
    "DEU": "Germany",
    "DNK": "Denmark",
    "DOM": "Dominican Republic",
    "ECU": "Ecuador",
    "EGY": "Egypt",
    "ESP": "Spain",
    "EST": "Estonia",
    "FIN": "Finland",
    "FRA": "France",
    "GBR": "United Kingdom",
    "GEO": "Georgia",
    "GRC": "Greece",
    "GTM": "Guatemala",
    "HKG": "Hong Kong SAR",
    "HND": "Honduras",
    "HRV": "Croatia",
    "HUN": "Hungary",
    "IDN": "Indonesia",
    "IND": "India",
    "IRL": "Ireland",
    "ISL": "Iceland",
    "ITA": "Italy",
    "JAM": "Jamaica",
    "JOR": "Jordan",
    "JPN": "Japan",
    "KAZ": "Kazakhstan",
    "KGZ": "Kyrgyz Republic",
    "KHM": "Cambodia",
    "KOR": "South Korea",
    "KOS": "Kosovo",
    "LKA": "Sri Lanka",
    "LTU": "Lithuania",
    "LUX": "Luxembourg",
    "LVA": "Latvia",
    "MAR": "Morocco",
    "MDA": "Moldova",
    "MEX": "Mexico",
    "MKD": "North Macedonia",
    "MLT": "Malta",
    "MNG": "Mongolia",
    "MUS": "Mauritius",
    "MYS": "Malaysia",
    "NIC": "Nicaragua",
    "NLD": "Netherlands",
    "NOR": "Norway",
    "NZL": "New Zealand",
    "PER": "Peru",
    "PHL": "Philippines",
    "POL": "Poland",
    "PRT": "Portugal",
    "PRY": "Paraguay",
    "ROU": "Romania",
    "RUS": "Russia",
    "SAU": "Saudi Arabia",
    "SGP": "Singapore",
    "SLV": "El Salvador",
    "SRB": "Serbia",
    "SVK": "Slovak Republic",
    "SVN": "Slovenia",
    "SWE": "Sweden",
    "THA": "Thailand",
    "TUN": "Tunisia",
    "TUR": "Turkey",
    "UKR": "Ukraine",
    "URY": "Uruguay",
    "USA": "United States",
    "ZAF": "South Africa",
}


class CbReservesProvider(Protocol):
    def fetch(self) -> CbReserves: ...


@dataclass(frozen=True, slots=True)
class _Dimension:
    id: str
    values: tuple[str, ...]


class ImfIrfclProvider:
    name = "imf_irfcl"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout_seconds: float = 20.0,
        max_response_bytes: int = 2_000_000,
        stale_after_days: int = 45,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(float(timeout_seconds))
            or not 1 <= float(timeout_seconds) <= 120
        ):
            raise ValueError("timeout_seconds must be between 1 and 120.")
        if (
            isinstance(max_response_bytes, bool)
            or not isinstance(max_response_bytes, int)
            or not 1_024 <= max_response_bytes <= 50_000_000
        ):
            raise ValueError(
                "max_response_bytes must be between 1024 and 50000000."
            )
        if (
            isinstance(stale_after_days, bool)
            or not isinstance(stale_after_days, int)
            or not 1 <= stale_after_days <= 365
        ):
            raise ValueError("stale_after_days must be between 1 and 365.")
        self._owns_client = client is None
        self._client = client or httpx.Client(
            follow_redirects=False,
            timeout=float(timeout_seconds),
        )
        self._timeout = float(timeout_seconds)
        self._max_response_bytes = max_response_bytes
        self._stale_after_days = stale_after_days
        self._now = now or (lambda: datetime.now(timezone.utc))

    def fetch(self) -> CbReserves:
        fetched_at = _utc(self._now())
        payload = self._fetch_payload(fetched_at)
        return parse_irfcl_payload(
            payload,
            as_of=fetched_at,
            stale_after_days=self._stale_after_days,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _fetch_payload(self, fetched_at: datetime) -> Any:
        start = shift_month(fetched_at.strftime("%Y-%m"), -QUERY_MONTH_LOOKBACK)
        indicators = "+".join(
            (
                CB_RESERVES_INDICATOR,
                GOLD_USD_INDICATOR,
                TOTAL_RESERVES_USD_INDICATOR,
            )
        )
        url = f"{IMF_IRFCL_BASE_URL}{IRFCL_DATA_PATH}"
        url += f"/*.{indicators}.{IRFCL_SECTOR}.M"
        params = {"c[TIME_PERIOD]": f"ge:{start}"}
        headers = {
            "Accept": "application/json",
            "User-Agent": _USER_AGENT,
        }
        chunks: list[bytes] = []
        total = 0
        try:
            with self._client.stream(
                "GET",
                url,
                params=params,
                headers=headers,
                timeout=self._timeout,
            ) as response:
                if response.status_code != 200:
                    raise IntelProviderError(
                        "IMF IRFCL request failed with HTTP "
                        f"{response.status_code}."
                    )
                content_type = response.headers.get("content-type", "")
                if content_type and "json" not in content_type.lower():
                    raise IntelProviderError(
                        "IMF IRFCL returned a non-JSON response."
                    )
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > self._max_response_bytes:
                        raise IntelProviderError(
                            "IMF IRFCL response exceeded the size limit."
                        )
                    chunks.append(chunk)
        except httpx.TimeoutException as exc:
            raise IntelProviderError("IMF IRFCL request timed out.") from exc
        except httpx.HTTPError as exc:
            raise IntelProviderError(
                f"IMF IRFCL request failed: {redact_text(str(exc))}"
            ) from exc
        try:
            return json.loads(b"".join(chunks).decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise IntelProviderError(
                "IMF IRFCL returned invalid JSON."
            ) from exc


def parse_irfcl_payload(
    payload: Any,
    *,
    as_of: datetime,
    stale_after_days: int = 45,
) -> CbReserves:
    fetched_at = _utc(as_of)
    fetched_text = fetched_at.isoformat(timespec="seconds")
    as_of_month = fetched_at.strftime("%Y-%m")
    if not isinstance(payload, dict):
        raise IntelProviderError("IMF IRFCL payload must be a JSON object.")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise IntelProviderError("IMF IRFCL payload is missing data.")
    datasets = data.get("dataSets")
    if (
        not isinstance(datasets, list)
        or not datasets
        or not isinstance(datasets[0], dict)
    ):
        raise IntelProviderError("IMF IRFCL payload is missing a dataset.")
    structures = data.get("structures")
    if (
        not isinstance(structures, list)
        or not structures
        or not isinstance(structures[0], dict)
    ):
        raise IntelProviderError("IMF IRFCL payload is missing a structure.")
    structure = structures[0]
    series_dims = _dimensions(structure, "series")
    if [dim.id for dim in series_dims] != [
        "COUNTRY",
        "INDICATOR",
        "SECTOR",
        "FREQUENCY",
    ]:
        raise IntelProviderError(
            "IMF IRFCL payload uses unexpected series dimensions."
        )
    observation_dims = _dimensions(structure, "observation")
    if not observation_dims or observation_dims[0].id != "TIME_PERIOD":
        raise IntelProviderError(
            "IMF IRFCL payload is missing the TIME_PERIOD dimension."
        )
    countries = series_dims[0].values
    indicators = series_dims[1].values
    sectors = series_dims[2].values
    frequencies = series_dims[3].values
    periods = tuple(
        _normalize_period(value) for value in observation_dims[0].values
    )
    series_root = datasets[0].get("series")
    if not isinstance(series_root, dict) or not series_root:
        raise IntelProviderError("IMF IRFCL payload contains no series.")
    observations: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)
    excluded_codes: set[str] = set()
    for raw_key, raw_series in series_root.items():
        if not isinstance(raw_key, str) or not isinstance(raw_series, dict):
            continue
        country, indicator = _resolve_series(
            raw_key,
            countries,
            indicators,
            sectors,
            frequencies,
        )
        if country is None or indicator is None:
            continue
        raw_obs = raw_series.get("observations")
        if not isinstance(raw_obs, dict):
            continue
        for raw_index, row in raw_obs.items():
            try:
                index = int(raw_index)
            except (TypeError, ValueError):
                continue
            if not 0 <= index < len(periods):
                continue
            month = periods[index]
            if month is None or month > as_of_month:
                continue
            if not isinstance(row, (list, tuple)) or not row:
                continue
            value = _finite_nonnegative(row[0])
            if value is None:
                continue
            if (
                indicator == CB_RESERVES_INDICATOR
                and value > MAX_PLAUSIBLE_HOLDER_OUNCES
            ):
                if _is_country(country):
                    excluded_codes.add(country)
                continue
            observations[(country, indicator)][month] = value

    ounces_by_country = {
        country: dict(month_values)
        for (country, indicator), month_values in observations.items()
        if indicator == CB_RESERVES_INDICATOR
        and _is_country(country)
        and month_values
    }
    if not ounces_by_country:
        raise IntelProviderError(
            "IMF IRFCL returned no usable ISO3 central-bank gold series."
        )
    warnings: list[str] = []
    if excluded_codes:
        warnings.append(
            "Excluded implausible IMF IRFCL gold values above "
            f"{MAX_PLAUSIBLE_HOLDER_TONNES:,.0f} t for: "
            + ", ".join(sorted(excluded_codes))
            + "."
        )
    all_months = {
        month for month_values in ounces_by_country.values() for month in month_values
    }
    latest_month = max(all_months)
    if len(all_months) < MIN_HISTORY_MONTHS:
        warnings.append(
            "Fewer than 12 monthly observations are available; numeric "
            "values are omitted."
        )
        return CbReserves(
            as_of_month=latest_month,
            indicator=CB_RESERVES_INDICATOR,
            value_is_ounces=True,
            total_tonnes=None,
            holders_count=None,
            top_holders=(),
            top_buyers_12m=(),
            top_sellers_12m=(),
            state=DataState.INSUFFICIENT_HISTORY,
            source=IMF_IRFCL_SOURCE,
            source_url=IMF_IRFCL_SOURCE_URL,
            fetched_at=fetched_text,
            methodology_version=CB_RESERVES_METHODOLOGY_VERSION,
            warnings=tuple(warnings),
        )
    holders: list[CbHolder] = []
    buyers: list[CbMover] = []
    sellers: list[CbMover] = []
    total_tonnes = 0.0
    missing_pct = 0
    lagging = 0
    for iso3 in sorted(ounces_by_country):
        month_values = ounces_by_country[iso3]
        holder_month = max(month_values)
        latest_ounces = month_values[holder_month]
        tonnes = latest_ounces / TROY_OUNCES_PER_TONNE
        total_tonnes += tonnes
        pct, pct_month = _pct_of_reserves(
            observations.get((iso3, GOLD_USD_INDICATOR), {}),
            observations.get((iso3, TOTAL_RESERVES_USD_INDICATOR), {}),
        )
        if pct is None:
            missing_pct += 1
        if holder_month != latest_month:
            lagging += 1
        name = COUNTRY_NAMES.get(iso3, iso3)
        holders.append(
            CbHolder(
                iso3=iso3,
                name=name,
                tonnes=round(tonnes, 2),
                pct_of_reserves=(
                    round(pct, 2) if pct is not None else None
                ),
                as_of_month=holder_month,
                pct_as_of_month=pct_month,
            )
        )
        prior_month = _prior_observation(
            month_values,
            shift_month(holder_month, -12),
        )
        if prior_month is None:
            continue
        delta = (
            latest_ounces - month_values[prior_month]
        ) / TROY_OUNCES_PER_TONNE
        rounded_delta = round(delta, 2)
        if rounded_delta > 0:
            buyers.append(
                CbMover(
                    iso3=iso3,
                    name=name,
                    delta_tonnes_12m=rounded_delta,
                    from_month=prior_month,
                    to_month=holder_month,
                )
            )
        elif rounded_delta < 0:
            sellers.append(
                CbMover(
                    iso3=iso3,
                    name=name,
                    delta_tonnes_12m=rounded_delta,
                    from_month=prior_month,
                    to_month=holder_month,
                )
            )
    if lagging:
        warnings.append(
            f"{lagging} of {len(holders)} holders report a month before "
            f"{latest_month}."
        )
    if missing_pct:
        warnings.append(
            "Percent of reserves is unavailable for "
            f"{missing_pct} of {len(holders)} holders."
        )
    warnings.append(IMF_VALUATION_CAVEAT)
    if not buyers and not sellers:
        warnings.append(
            "No 12-month changes could be computed from the available "
            "holder history."
        )
    top_holders = tuple(
        sorted(
            holders,
            key=lambda item: (-item.tonnes, item.iso3),
        )[:TOP_LIMIT]
    )
    top_buyers = tuple(
        sorted(
            buyers,
            key=lambda item: (-item.delta_tonnes_12m, item.iso3),
        )[:TOP_LIMIT]
    )
    top_sellers = tuple(
        sorted(
            sellers,
            key=lambda item: (item.delta_tonnes_12m, item.iso3),
        )[:TOP_LIMIT]
    )
    section = CbReserves(
        as_of_month=latest_month,
        indicator=CB_RESERVES_INDICATOR,
        value_is_ounces=True,
        total_tonnes=round(total_tonnes, 2),
        holders_count=len(holders),
        top_holders=top_holders,
        top_buyers_12m=top_buyers,
        top_sellers_12m=top_sellers,
        state=DataState.OK,
        source=IMF_IRFCL_SOURCE,
        source_url=IMF_IRFCL_SOURCE_URL,
        fetched_at=fetched_text,
        methodology_version=CB_RESERVES_METHODOLOGY_VERSION,
        warnings=tuple(warnings),
    )
    return apply_staleness(
        section,
        now=fetched_at,
        stale_after_days=stale_after_days,
    )


def apply_staleness(
    section: CbReserves,
    *,
    now: datetime,
    stale_after_days: int = 45,
) -> CbReserves:
    if (
        isinstance(stale_after_days, bool)
        or not isinstance(stale_after_days, int)
        or not 1 <= stale_after_days <= 365
    ):
        raise ValueError("stale_after_days must be between 1 and 365.")
    if (
        section.state not in (DataState.OK, DataState.STALE)
        or section.as_of_month is None
    ):
        return section
    current = _utc(now)
    age_days = (current.date() - month_end(section.as_of_month)).days
    base_warnings = tuple(
        warning
        for warning in section.warnings
        if not warning.startswith(STALE_WARNING_PREFIX)
    )
    if age_days > stale_after_days:
        warning = (
            f"{STALE_WARNING_PREFIX}{section.as_of_month} is {age_days} "
            f"days old (threshold {stale_after_days}d)."
        )
        return replace(
            section,
            state=DataState.STALE,
            warnings=base_warnings + (warning,),
        )
    return replace(section, state=DataState.OK, warnings=base_warnings)


def error_cb_reserves(
    message: str,
    *,
    fetched_at: datetime,
) -> CbReserves:
    stamp = _utc(fetched_at).isoformat(timespec="seconds")
    text = redact_text(" ".join(str(message).split()))
    if not text:
        text = "IMF IRFCL is unavailable."
    return CbReserves(
        as_of_month=None,
        indicator=CB_RESERVES_INDICATOR,
        value_is_ounces=True,
        total_tonnes=None,
        holders_count=None,
        top_holders=(),
        top_buyers_12m=(),
        top_sellers_12m=(),
        state=DataState.ERROR,
        source=IMF_IRFCL_SOURCE,
        source_url=IMF_IRFCL_SOURCE_URL,
        fetched_at=stamp,
        methodology_version=CB_RESERVES_METHODOLOGY_VERSION,
        warnings=(text,),
    )


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("timestamp must be a datetime.")
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _dimensions(
    structure: Mapping[str, Any],
    section: str,
) -> list[_Dimension]:
    dimensions = structure.get("dimensions")
    if not isinstance(dimensions, dict):
        raise IntelProviderError(
            "IMF IRFCL structure is missing dimensions."
        )
    raw = dimensions.get(section)
    if not isinstance(raw, list):
        raise IntelProviderError(
            f"IMF IRFCL structure is missing {section} dimensions."
        )
    result: list[_Dimension] = []
    for item in raw:
        if not isinstance(item, dict):
            raise IntelProviderError(
                "IMF IRFCL structure dimension is invalid."
            )
        dim_id = item.get("id")
        values = item.get("values")
        if not isinstance(dim_id, str) or not isinstance(values, list):
            raise IntelProviderError(
                "IMF IRFCL structure dimension is invalid."
            )
        codes: list[str] = []
        for value in values:
            if not isinstance(value, dict):
                raise IntelProviderError(
                    "IMF IRFCL dimension value is invalid."
                )
            code = value.get("id")
            if code is None:
                code = value.get("value")
            if not isinstance(code, str) or not code:
                raise IntelProviderError(
                    "IMF IRFCL dimension value is invalid."
                )
            codes.append(code)
        result.append(_Dimension(dim_id, tuple(codes)))
    return result


def _resolve_series(
    raw_key: str,
    countries: tuple[str, ...],
    indicators: tuple[str, ...],
    sectors: tuple[str, ...],
    frequencies: tuple[str, ...],
) -> tuple[str | None, str | None]:
    parts = raw_key.split(":")
    if len(parts) != 4:
        return None, None
    try:
        indices = [int(part) for part in parts]
    except ValueError:
        return None, None
    if any(index < 0 for index in indices):
        return None, None
    try:
        country = countries[indices[0]]
        indicator = indicators[indices[1]]
        sector = sectors[indices[2]]
        frequency = frequencies[indices[3]]
    except IndexError:
        return None, None
    if (
        sector != IRFCL_SECTOR
        or frequency != "M"
        or indicator not in _KNOWN_INDICATORS
    ):
        return None, None
    return country, indicator


def _normalize_period(value: str) -> str | None:
    match = _PERIOD_RE.match(value)
    if match is None:
        return None
    if not 1900 <= int(match.group(1)) <= 2200:
        return None
    return f"{match.group(1)}-{match.group(2)}"


def _finite_nonnegative(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            value = float(text)
        except ValueError:
            return None
    if not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _is_country(code: str) -> bool:
    return _ISO3_RE.match(code) is not None and code not in EXCLUDED_AREA_CODES


def _pct_of_reserves(
    gold_usd: Mapping[str, float],
    total_usd: Mapping[str, float],
) -> tuple[float | None, str | None]:
    common = sorted(set(gold_usd) & set(total_usd))
    if not common:
        return None, None
    month = common[-1]
    total = total_usd[month]
    gold = gold_usd[month]
    if total <= 0 or gold < 0:
        return None, None
    pct = gold / total * 100.0
    if not math.isfinite(pct) or pct < 0:
        return None, None
    return pct, month


def _prior_observation(
    month_values: Mapping[str, float],
    target: str,
) -> str | None:
    for lag in range(0, MOVER_MAX_LAG_MONTHS + 1):
        candidate = shift_month(target, -lag)
        if candidate in month_values:
            return candidate
    return None


__all__ = [
    "COUNTRY_NAMES",
    "EXCLUDED_AREA_CODES",
    "GOLD_USD_INDICATOR",
    "IMF_IRFCL_BASE_URL",
    "IRFCL_DATA_PATH",
    "IRFCL_SECTOR",
    "MAX_PLAUSIBLE_HOLDER_TONNES",
    "TOTAL_RESERVES_USD_INDICATOR",
    "TROY_OUNCES_PER_TONNE",
    "CbReservesProvider",
    "ImfIrfclProvider",
    "apply_staleness",
    "error_cb_reserves",
    "parse_irfcl_payload",
]
