"""Atlanta Fed Market Probability Tracker XLSX provider and parser."""

from __future__ import annotations

import io
import math
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

import httpx

from jarvis_ext.intel.errors import IntelProviderError
from jarvis_ext.intel.fed.types import (
    MPT_DATA_URL,
    FED_PROBABILITY_TOLERANCE,
    FedQuarterWindow,
)
from jarvis_ext.security.redaction import redact_text

_USER_AGENT = "JARVIS/0.1 (local read-only Fed market context)"
_FIELD_MEAN = "Rate: mean"
_FIELD_P25 = "Rate: 25th percentile"
_FIELD_MODE = "Rate: mode"
_FIELD_P75 = "Rate: 75th percentile"
_FIELD_CUT = "Prob: cut"
_FIELD_HIKE = "Prob: hike"
_RATE_FIELDS = (_FIELD_MEAN, _FIELD_P25, _FIELD_MODE, _FIELD_P75)
_TARGET_RANGE = re.compile(
    r"^(-?\d+)\s*bps\s*-\s*(-?\d+)\s*bps$"
)
_RANGE_LABEL = re.compile(
    r"^(-?\d+)\s*bps\s*-\s*(-?\d+)\s*bps$"
)
_EXCEL_EPOCH_1900 = date(1899, 12, 30)
_EXCEL_EPOCH_1904 = date(1904, 1, 1)
_HEADER = ("date", "reference_start", "target_range", "field", "value")


@dataclass(frozen=True, slots=True)
class MPTObservation:
    observation_date: str
    windows: tuple[FedQuarterWindow, ...]

    def __post_init__(self) -> None:
        parsed = _iso_date(self.observation_date, "observation_date")
        if len(self.windows) < 1:
            raise ValueError("MPT observation must include windows.")
        if any(
            not isinstance(window, FedQuarterWindow)
            for window in self.windows
        ):
            raise ValueError("MPT windows must contain FedQuarterWindow values.")
        starts = [window.reference_start for window in self.windows]
        if starts != sorted(starts) or len(set(starts)) != len(starts):
            raise ValueError("MPT windows must be unique and sorted.")
        if any(
            _iso_date(start, "reference_start") < parsed for start in starts
        ):
            raise ValueError(
                "MPT observation windows must not predate observation_date."
            )


@dataclass(frozen=True, slots=True)
class MPTSnapshot:
    latest: MPTObservation
    previous: MPTObservation | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.latest, MPTObservation):
            raise ValueError("MPT latest must be an MPTObservation.")
        if self.previous is not None:
            if not isinstance(self.previous, MPTObservation):
                raise ValueError("MPT previous must be an MPTObservation.")
            if self.previous.observation_date >= self.latest.observation_date:
                raise ValueError(
                    "MPT previous observation must precede latest."
                )


class MPTProvider(Protocol):
    def fetch(self) -> MPTSnapshot:
        ...


def parse_mpt_xlsx(payload: bytes) -> MPTSnapshot:
    if not isinstance(payload, (bytes, bytearray)) or not payload:
        raise IntelProviderError("MPT returned an empty XLSX payload.")
    if bytes(payload[:4]) != b"PK\x03\x04":
        raise IntelProviderError("MPT returned an invalid XLSX payload.")
    try:
        with zipfile.ZipFile(io.BytesIO(bytes(payload))) as archive:
            names = set(archive.namelist())
            if "xl/workbook.xml" not in names:
                raise IntelProviderError(
                    "MPT workbook is missing xl/workbook.xml."
                )
            if "xl/_rels/workbook.xml.rels" not in names:
                raise IntelProviderError(
                    "MPT workbook is missing its relationships file."
                )
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            date1904 = _uses_1904_dates(workbook)
            sheet_relationship = _data_sheet_relationship(workbook)
            relationships = ET.fromstring(
                archive.read("xl/_rels/workbook.xml.rels")
            )
            target = _relationship_target(
                relationships, sheet_relationship
            )
            sheet_path = _resolve_sheet_path(target)
            if sheet_path not in names:
                raise IntelProviderError(
                    "MPT DATA worksheet is missing from the workbook."
                )
            shared = _read_shared_strings(archive, names)
            kept: dict[str, list[tuple[str, str, str, float]]] = {}
            header_seen = False
            with archive.open(sheet_path) as stream:
                for _, element in ET.iterparse(stream, events=("end",)):
                    if _local(element.tag) != "row":
                        continue
                    values = _row_values(element, shared)
                    element.clear()
                    if values is None:
                        continue
                    if not header_seen:
                        if tuple(item.lower() for item in values) != _HEADER:
                            raise IntelProviderError(
                                "MPT DATA worksheet header is unexpected."
                            )
                        header_seen = True
                        continue
                    _record_row(
                        kept,
                        values,
                        date1904=date1904,
                    )
            if not header_seen:
                raise IntelProviderError(
                    "MPT DATA worksheet has no header row."
                )
            if not kept:
                raise IntelProviderError(
                    "MPT DATA worksheet has no observation rows."
                )
            dates = sorted(kept, reverse=True)
            latest = _build_observation(dates[0], kept[dates[0]])
            previous = (
                _build_observation(dates[1], kept[dates[1]])
                if len(dates) >= 2
                else None
            )
            return MPTSnapshot(latest=latest, previous=previous)
    except IntelProviderError:
        raise
    except (
        ET.ParseError,
        ValueError,
        KeyError,
        OSError,
        zipfile.BadZipFile,
    ) as exc:
        raise IntelProviderError(
            f"MPT XLSX is invalid: {_clean(exc)}"
        ) from exc


def _record_row(
    kept: dict[str, list[tuple[str, str, str, float]]],
    values: tuple[str, ...],
    *,
    date1904: bool,
) -> None:
    date_text = _iso_date(values[0], "date")
    reference_start = _reference_start(values[1], date1904=date1904)
    target_range = _target_range(values[2])
    field = values[3].strip()
    if not field:
        raise ValueError("field must not be empty.")
    number = _number_text(values[4], "value")
    row = (reference_start, target_range, field, number)
    if date_text in kept:
        kept[date_text].append(row)
        return
    if len(kept) < 2:
        kept[date_text] = [row]
        return
    oldest = min(kept)
    if date_text > oldest:
        del kept[oldest]
        kept[date_text] = [row]


def _build_observation(
    observation_date: str,
    rows: list[tuple[str, str, str, float]],
) -> MPTObservation:
    grouped: dict[str, tuple[str, dict[str, float]]] = {}
    for reference_start, target_range, field, value in rows:
        if reference_start in grouped:
            existing_range, fields = grouped[reference_start]
            if existing_range != target_range:
                raise ValueError(
                    f"conflicting target ranges for {reference_start}."
                )
        else:
            fields = {}
            grouped[reference_start] = (target_range, fields)
        if field in fields:
            raise ValueError(
                f"duplicate field {field!r} for {reference_start}."
            )
        fields[field] = value
    windows = tuple(
        _window_from_fields(
            reference_start,
            target_range,
            fields,
        )
        for reference_start, (target_range, fields) in sorted(
            grouped.items()
        )
    )
    return MPTObservation(
        observation_date=observation_date,
        windows=windows,
    )


def _window_from_fields(
    reference_start: str,
    target_range: str,
    fields: dict[str, float],
) -> FedQuarterWindow:
    target_field = f"Prob: {target_range}"
    required = (
        _FIELD_MEAN,
        _FIELD_P25,
        _FIELD_MODE,
        _FIELD_P75,
        _FIELD_CUT,
        _FIELD_HIKE,
        target_field,
    )
    missing = [name for name in required if name not in fields]
    if missing:
        raise ValueError(
            f"missing MPT fields for {reference_start}: "
            + ", ".join(missing)
        )
    for field in fields:
        if field in _RATE_FIELDS or field in (_FIELD_CUT, _FIELD_HIKE):
            continue
        if field.startswith("Prob: "):
            label = field[len("Prob: ") :].strip()
            if _RANGE_LABEL.fullmatch(label) is None:
                raise ValueError(f"invalid MPT probability field: {field}")
            continue
        raise ValueError(f"unknown MPT field: {field}")
    p_cut = fields[_FIELD_CUT]
    p_in_range = fields[target_field]
    p_hike = fields[_FIELD_HIKE]
    if abs((p_cut + p_in_range + p_hike) - 100.0) > (
        FED_PROBABILITY_TOLERANCE
    ):
        raise ValueError(
            "outcome probabilities must sum to 100 within tolerance."
        )
    return FedQuarterWindow(
        reference_start=reference_start,
        target_range=target_range,
        p_cut=p_cut,
        p_in_range=p_in_range,
        p_hike=p_hike,
        mean_rate_bps=fields[_FIELD_MEAN],
        p25_bps=fields[_FIELD_P25],
        p75_bps=fields[_FIELD_P75],
        mode_bps=fields[_FIELD_MODE],
    )


def _uses_1904_dates(workbook: ET.Element) -> bool:
    for element in workbook.iter():
        if _local(element.tag) != "workbookPr":
            continue
        value = element.attrib.get("date1904", "")
        return value.strip().lower() in ("1", "true")
    return False


def _data_sheet_relationship(workbook: ET.Element) -> str:
    for element in workbook.iter():
        if _local(element.tag) != "sheet":
            continue
        if element.attrib.get("name", "").strip().upper() != "DATA":
            continue
        for key, value in element.attrib.items():
            if _local(key) == "id" and value.strip():
                return value.strip()
    raise IntelProviderError("MPT workbook is missing the DATA sheet.")


def _relationship_target(relationships: ET.Element, rel_id: str) -> str:
    for element in relationships.iter():
        if _local(element.tag) != "Relationship":
            continue
        if element.attrib.get("Id", "").strip() == rel_id:
            target = element.attrib.get("Target", "").strip()
            if target:
                return target
    raise IntelProviderError(
        "MPT workbook DATA sheet relationship is missing."
    )


def _resolve_sheet_path(target: str) -> str:
    text = target.replace("\\", "/")
    if text.startswith("/"):
        path = posixpath.normpath(text.lstrip("/"))
    else:
        path = posixpath.normpath(posixpath.join("xl", text))
    if path.startswith("../") or path == "..":
        raise IntelProviderError("MPT worksheet path is invalid.")
    return path


def _read_shared_strings(
    archive: zipfile.ZipFile,
    names: set[str],
) -> tuple[str, ...]:
    path = "xl/sharedStrings.xml"
    if path not in names:
        return ()
    root = ET.fromstring(archive.read(path))
    values: list[str] = []
    for element in root:
        if _local(element.tag) != "si":
            continue
        values.append(
            "".join(
                node.text or ""
                for node in element.iter()
                if _local(node.tag) == "t"
            )
        )
    return tuple(values)


def _row_values(
    row: ET.Element,
    shared: tuple[str, ...],
) -> tuple[str, ...] | None:
    cells: dict[int, str] = {}
    next_index = 0
    for element in row:
        if _local(element.tag) != "c":
            continue
        reference = element.attrib.get("r", "").strip()
        index = _column_index(reference) if reference else next_index
        next_index = index + 1
        value = _cell_value(element, shared)
        if value is None or not value.strip():
            continue
        if index > 4:
            raise ValueError("MPT DATA worksheet has unexpected columns.")
        cells[index] = value.strip()
    if not cells:
        return None
    if any(index not in cells for index in range(5)):
        raise ValueError("MPT DATA row must have five populated columns.")
    return tuple(cells[index] for index in range(5))


def _column_index(reference: str) -> int:
    letters = []
    for character in reference:
        if character.isalpha():
            letters.append(character.upper())
        else:
            break
    if not letters:
        raise ValueError("MPT cell reference is invalid.")
    index = 0
    for letter in letters:
        index = index * 26 + (ord(letter) - ord("A") + 1)
    return index - 1


def _cell_value(
    cell: ET.Element,
    shared: tuple[str, ...],
) -> str | None:
    cell_type = cell.attrib.get("t", "").strip()
    if cell_type == "inlineStr":
        return "".join(
            node.text or ""
            for node in cell.iter()
            if _local(node.tag) == "t"
        )
    raw: str | None = None
    for child in cell:
        if _local(child.tag) == "v":
            raw = child.text
            break
    if raw is None:
        return None
    if cell_type == "s":
        try:
            index = int(raw.strip())
            return shared[index]
        except (ValueError, IndexError):
            raise ValueError("MPT shared string reference is invalid.") from None
    return raw


def _iso_date(value: str, name: str) -> str:
    text = value.strip()
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        raise ValueError(f"{name} must be a YYYY-MM-DD date.")
    try:
        parsed = date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{name} must be a YYYY-MM-DD date.") from None
    if not 1900 <= parsed.year <= 2200:
        raise ValueError(f"{name} must be between 1900 and 2200.")
    return text


def _reference_start(value: str, *, date1904: bool) -> str:
    text = value.strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        return _iso_date(text, "reference_start")
    serial_value = _number_text(text, "reference_start")
    serial = int(serial_value)
    if abs(serial_value - serial) > 0.001:
        raise ValueError("reference_start Excel serial must be an integer.")
    if serial < 1:
        raise ValueError("reference_start Excel serial must be positive.")
    epoch = _EXCEL_EPOCH_1904 if date1904 else _EXCEL_EPOCH_1900
    try:
        result = epoch + timedelta(days=serial)
    except OverflowError:
        raise ValueError("reference_start Excel serial is out of range.") from None
    if not 1900 <= result.year <= 2200:
        raise ValueError("reference_start is out of range.")
    return result.isoformat()


def _target_range(value: str) -> str:
    text = value.strip()
    match = _TARGET_RANGE.fullmatch(text)
    if match is None:
        raise ValueError("target_range must be '<lower>bps - <upper>bps'.")
    lower = int(match.group(1))
    upper = int(match.group(2))
    if lower >= upper:
        raise ValueError("target_range lower bound must be below upper bound.")
    return text


def _number_text(value: str, name: str) -> float:
    text = value.strip()
    if not text:
        raise ValueError(f"{name} must be a finite number.")
    try:
        number = float(text)
    except ValueError:
        raise ValueError(f"{name} must be a finite number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _clean(exc: Exception) -> str:
    text = redact_text(" ".join(str(exc).split()))
    return text or exc.__class__.__name__


class AtlantaFedMptProvider:
    name = "atlanta_fed_mpt"

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout_seconds: float = 30.0,
        max_response_bytes: int = 20_000_000,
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
        self._owns_client = client is None
        self._client = client or httpx.Client(
            follow_redirects=False,
            timeout=float(timeout_seconds),
        )
        self._timeout = float(timeout_seconds)
        self._max_response_bytes = max_response_bytes

    def fetch(self) -> MPTSnapshot:
        return parse_mpt_xlsx(self._fetch_payload())

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _fetch_payload(self) -> bytes:
        headers = {
            "Accept": (
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            "User-Agent": _USER_AGENT,
        }
        chunks: list[bytes] = []
        total = 0
        try:
            with self._client.stream(
                "GET",
                MPT_DATA_URL,
                headers=headers,
                timeout=self._timeout,
            ) as response:
                if response.status_code != 200:
                    raise IntelProviderError(
                        "Atlanta Fed MPT request failed with HTTP "
                        f"{response.status_code}."
                    )
                content_type = response.headers.get("content-type", "").lower()
                if content_type and not any(
                    token in content_type
                    for token in ("spreadsheetml", "zip", "octet-stream")
                ):
                    raise IntelProviderError(
                        "Atlanta Fed MPT returned a non-XLSX response."
                    )
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > self._max_response_bytes:
                        raise IntelProviderError(
                            "Atlanta Fed MPT response exceeded the size limit."
                        )
                    chunks.append(chunk)
        except httpx.TimeoutException as exc:
            raise IntelProviderError(
                "Atlanta Fed MPT request timed out."
            ) from exc
        except httpx.HTTPError as exc:
            raise IntelProviderError(
                "Atlanta Fed MPT request failed: "
                f"{redact_text(str(exc))}"
            ) from exc
        payload = b"".join(chunks)
        if not payload:
            raise IntelProviderError("Atlanta Fed MPT returned an empty payload.")
        return payload


__all__ = [
    "AtlantaFedMptProvider",
    "MPTObservation",
    "MPTProvider",
    "MPTSnapshot",
    "parse_mpt_xlsx",
]
