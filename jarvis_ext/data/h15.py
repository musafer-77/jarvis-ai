"""Federal Reserve H.15 XML macro provider for US Treasury yields."""

from __future__ import annotations

import io
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from typing import Any, Callable

import httpx

from jarvis_ext.data.macro import (
    MACRO_SYMBOLS,
    MacroSpec,
    macro_daily_interval,
    macro_meta,
    macro_quote_from_points,
    macro_range_start,
    macro_series_from_points,
    normalize_macro,
)
from jarvis_ext.data.price import PriceError, PriceQuote, PriceSeries, to_float

_BASE_URL = "https://www.federalreserve.gov"
_PATH = "/releases/h15/data/FRB_h15_xml.zip"
_SOURCE_URL = "https://www.federalreserve.gov/releases/h15/"
_USER_AGENT = "JARVIS/0.1 (local research)"
_QUOTE_RANGE = "5d"
_MISSING_VALUE = -9999.0


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class FedH15MacroProvider:
    """Macro provider backed by the official Federal Reserve H.15 XML archive."""

    name = "fed_h15_macro"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
        today: Callable[[], date] | None = None,
    ) -> None:
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=_BASE_URL,
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/zip"},
        )
        self._today = today or (lambda: datetime.now(timezone.utc).date())
        self._series: dict[str, tuple[tuple[str, float], ...]] | None = None

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "FedH15MacroProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def _download(self) -> bytes:
        try:
            response = self._client.get(_PATH)
        except httpx.TimeoutException:
            raise PriceError("Federal Reserve H.15 did not answer in time.") from None
        except httpx.HTTPError:
            raise PriceError("Federal Reserve H.15 could not be reached.") from None
        if response.status_code != 200:
            raise PriceError(
                f"Federal Reserve H.15 returned HTTP {response.status_code}."
            )
        if not response.content:
            raise PriceError("Federal Reserve H.15 returned an empty archive.")
        return response.content

    def _parse(self, content: bytes) -> dict[str, tuple[tuple[str, float], ...]]:
        wanted = {
            spec.h15_series
            for spec in MACRO_SYMBOLS.values()
            if spec.h15_series is not None
        }
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                member = next(
                    (
                        name
                        for name in archive.namelist()
                        if name.rsplit("/", 1)[-1].lower() == "h15_data.xml"
                    ),
                    None,
                )
                if member is None:
                    raise PriceError(
                        "Federal Reserve H.15 archive has no H15_data.xml member."
                    )
                root = ET.fromstring(archive.read(member))
        except PriceError:
            raise
        except zipfile.BadZipFile:
            raise PriceError(
                "Federal Reserve H.15 returned an invalid zip archive."
            ) from None
        except ET.ParseError:
            raise PriceError(
                "Federal Reserve H.15 returned unreadable XML."
            ) from None

        collected: dict[str, dict[str, float]] = {}
        for element in root.iter():
            if _local_name(element.tag) != "Series":
                continue
            series_id = element.attrib.get("SERIES_NAME", "").strip()
            if series_id not in wanted:
                continue
            values = collected.setdefault(series_id, {})
            for observation in element:
                if _local_name(observation.tag) != "Obs":
                    continue
                if observation.attrib.get("OBS_STATUS", "").strip().upper() == "ND":
                    continue
                raw_date = observation.attrib.get("TIME_PERIOD", "").strip()
                raw_value = observation.attrib.get("OBS_VALUE", "").strip()
                if not raw_date or not raw_value:
                    continue
                value = to_float(raw_value)
                if value is None or value == _MISSING_VALUE:
                    continue
                try:
                    moment = date.fromisoformat(raw_date).isoformat()
                except ValueError:
                    continue
                values[moment] = value
        return {
            series_id: tuple(sorted(values.items()))
            for series_id, values in collected.items()
            if values
        }

    def _load(self) -> dict[str, tuple[tuple[str, float], ...]]:
        if self._series is None:
            self._series = self._parse(self._download())
        return self._series

    def _points(
        self, resolved: str, range_: str
    ) -> tuple[MacroSpec, str, tuple[tuple[str, float], ...]]:
        spec = MACRO_SYMBOLS[resolved]
        series_id = spec.h15_series
        if series_id is None:
            raise PriceError(f"Federal Reserve H.15 has no series for {resolved}.")
        observations = self._load().get(series_id)
        if not observations:
            raise PriceError(
                f"Federal Reserve H.15 series {series_id} is unavailable."
            )
        start = macro_range_start(range_, today=self._today()).isoformat()
        points = tuple(
            (moment, value)
            for moment, value in observations
            if moment >= start
        )
        if not points:
            raise PriceError(
                f"Federal Reserve H.15 has no observations for {resolved} "
                f"in range {range_}."
            )
        return spec, series_id, points

    def quote(self, key: str) -> PriceQuote:
        resolved = normalize_macro(key)
        spec, series_id, points = self._points(resolved, _QUOTE_RANGE)
        metadata = {
            **macro_meta(spec, resolved, source_url=_SOURCE_URL),
            "provider_series": series_id,
        }
        return macro_quote_from_points(
            resolved,
            points,
            source=self.name,
            name=spec.instrument or f"Federal Reserve H.15 {series_id}",
            metadata=metadata,
        )

    def time_series(
        self,
        key: str,
        *,
        range_: str = "5d",
        interval: str = "1d",
    ) -> PriceSeries:
        resolved = normalize_macro(key)
        macro_daily_interval(interval)
        spec, series_id, points = self._points(resolved, range_)
        metadata = {
            **macro_meta(spec, resolved, source_url=_SOURCE_URL),
            "provider_series": series_id,
        }
        return macro_series_from_points(
            resolved,
            points,
            source=self.name,
            range_=range_,
            interval=interval,
            metadata=metadata,
        )

    def health(self) -> bool:
        try:
            self.quote("US10Y")
        except (PriceError, ValueError):
            return False
        return True


__all__ = ["FedH15MacroProvider"]
