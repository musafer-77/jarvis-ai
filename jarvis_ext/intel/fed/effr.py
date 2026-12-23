"""New York Fed EFFR CSV provider and parser."""

from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime, timedelta, timezone
from typing import Callable, Protocol

import httpx

from jarvis_ext.intel.errors import IntelProviderError
from jarvis_ext.intel.fed.types import (
    NY_FED_SOURCE_URL,
    EffrSnapshot,
)
from jarvis_ext.security.redaction import redact_text

_USER_AGENT = "JARVIS/0.1 (local read-only Fed market context)"
_REQUIRED_COLUMNS = (
    "Effective Date",
    "Rate Type",
    "Rate (%)",
    "Target Rate From (%)",
    "Target Rate To (%)",
)
_LOOKBACK_DAYS = 14


class EffrProvider(Protocol):
    def fetch(self, observation_date: date | None = None) -> EffrSnapshot:
        ...


def parse_effr_csv(payload: bytes) -> EffrSnapshot:
    if not isinstance(payload, (bytes, bytearray)) or not payload:
        raise IntelProviderError("NY Fed EFFR returned an empty CSV payload.")
    try:
        text = bytes(payload).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise IntelProviderError("NY Fed EFFR CSV is not valid UTF-8.") from exc
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        if reader.fieldnames is None:
            raise IntelProviderError("NY Fed EFFR CSV has no header row.")
        columns = {
            name.strip(): name
            for name in reader.fieldnames
            if isinstance(name, str) and name.strip()
        }
        missing = [name for name in _REQUIRED_COLUMNS if name not in columns]
        if missing:
            raise IntelProviderError(
                "NY Fed EFFR CSV is missing columns: " + ", ".join(missing)
            )
        latest_by_date: dict[str, EffrSnapshot] = {}
        for row in reader:
            rate_type = _cell(row, columns, "Rate Type").strip()
            if rate_type != "EFFR":
                continue
            effective = _parse_us_date(
                _cell(row, columns, "Effective Date")
            )
            snapshot = EffrSnapshot(
                effective_date=effective,
                rate_pct=_parse_number(
                    _cell(row, columns, "Rate (%)"), "Rate (%)"
                ),
                target_lower_pct=_parse_number(
                    _cell(row, columns, "Target Rate From (%)"),
                    "Target Rate From (%)",
                ),
                target_upper_pct=_parse_number(
                    _cell(row, columns, "Target Rate To (%)"),
                    "Target Rate To (%)",
                ),
            )
            existing = latest_by_date.get(effective)
            if existing is not None and existing != snapshot:
                raise IntelProviderError(
                    f"NY Fed EFFR CSV has conflicting rows for {effective}."
                )
            latest_by_date[effective] = snapshot
        if not latest_by_date:
            raise IntelProviderError("NY Fed EFFR CSV has no EFFR rows.")
        return latest_by_date[max(latest_by_date)]
    except IntelProviderError:
        raise
    except (csv.Error, TypeError, ValueError) as exc:
        raise IntelProviderError(
            f"NY Fed EFFR CSV is invalid: {_clean(exc)}"
        ) from exc


def _cell(
    row: dict[str, str | None],
    columns: dict[str, str],
    name: str,
) -> str:
    value = row.get(columns[name])
    if value is None:
        raise ValueError(f"{name} is missing.")
    return value


def _parse_us_date(value: str) -> str:
    text = value.strip()
    if not text:
        raise ValueError("Effective Date is empty.")
    try:
        parsed = datetime.strptime(text, "%m/%d/%Y").date()
    except ValueError:
        raise ValueError("Effective Date must be MM/DD/YYYY.") from None
    if not 1900 <= parsed.year <= 2200:
        raise ValueError("Effective Date is out of range.")
    return parsed.isoformat()


def _parse_number(value: str, name: str) -> float:
    text = value.strip()
    if not text:
        raise ValueError(f"{name} is empty.")
    try:
        number = float(text)
    except ValueError:
        raise ValueError(f"{name} must be a finite number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _clean(exc: Exception) -> str:
    text = redact_text(" ".join(str(exc).split()))
    return text or exc.__class__.__name__


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _end_date(
    observation_date: date | None,
    now: datetime,
) -> date:
    if observation_date is None:
        return _utc(now).date()
    if isinstance(observation_date, datetime):
        return _utc(observation_date).date()
    if isinstance(observation_date, date):
        return observation_date
    raise ValueError("observation_date must be a date.")


class NyFedEffrProvider:
    name = "ny_fed_effr"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout_seconds: float = 30.0,
        max_response_bytes: int = 20_000_000,
        now: Callable[[], datetime] | None = None,
        lookback_days: int = _LOOKBACK_DAYS,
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
            isinstance(lookback_days, bool)
            or not isinstance(lookback_days, int)
            or not 1 <= lookback_days <= 60
        ):
            raise ValueError("lookback_days must be between 1 and 60.")
        self._owns_client = client is None
        self._client = client or httpx.Client(
            follow_redirects=False,
            timeout=float(timeout_seconds),
        )
        self._timeout = float(timeout_seconds)
        self._max_response_bytes = max_response_bytes
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._lookback_days = lookback_days

    def fetch(self, observation_date: date | None = None) -> EffrSnapshot:
        return parse_effr_csv(self._fetch_payload(observation_date))

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _fetch_payload(self, observation_date: date | None = None) -> bytes:
        end = _end_date(observation_date, self._now())
        start = end - timedelta(days=self._lookback_days)
        params = {
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
        }
        headers = {
            "Accept": "text/csv",
            "User-Agent": _USER_AGENT,
        }
        chunks: list[bytes] = []
        total = 0
        try:
            with self._client.stream(
                "GET",
                NY_FED_SOURCE_URL,
                params=params,
                headers=headers,
                timeout=self._timeout,
            ) as response:
                if response.status_code != 200:
                    raise IntelProviderError(
                        "NY Fed EFFR request failed with HTTP "
                        f"{response.status_code}."
                    )
                content_type = response.headers.get("content-type", "").lower()
                if content_type and not any(
                    token in content_type
                    for token in ("csv", "text/plain", "octet-stream")
                ):
                    raise IntelProviderError(
                        "NY Fed EFFR returned a non-CSV response."
                    )
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > self._max_response_bytes:
                        raise IntelProviderError(
                            "NY Fed EFFR response exceeded the size limit."
                        )
                    chunks.append(chunk)
        except httpx.TimeoutException as exc:
            raise IntelProviderError("NY Fed EFFR request timed out.") from exc
        except httpx.HTTPError as exc:
            raise IntelProviderError(
                "NY Fed EFFR request failed: "
                f"{redact_text(str(exc))}"
            ) from exc
        payload = b"".join(chunks)
        if not payload:
            raise IntelProviderError("NY Fed EFFR returned an empty payload.")
        return payload


__all__ = [
    "EffrProvider",
    "NyFedEffrProvider",
    "parse_effr_csv",
]
