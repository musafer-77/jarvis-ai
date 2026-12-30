"""Parse local CME service payloads into bounded validated types."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from jarvis_ext.cme.types import (
    CME_MAX_GOLD_CONTRACTS,
    CME_MAX_MEETINGS,
    CME_MAX_SOFR_CONTRACTS,
    GOLD_SYMBOLS,
    SOFR_SYMBOLS,
    CmeFedMeeting,
    CmeFedwatch,
    CmeGold,
    CmeGoldContract,
    CmeGoldQuote,
    CmeGoldSymbol,
    CmeRateProbability,
    CmeRepricing,
    CmeSofrContract,
    CmeSofrCurve,
    CmeSofrSymbol,
)


def _mapping(value: object, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a JSON object.")
    return value


def _optional_text(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _repricing_date(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("repricing date must be a non-empty string.")
    text = value.strip()
    for pattern in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError("repricing date must be YYYY-MM-DD or MM/DD/YYYY.")


def parse_gold_payload(value: object) -> CmeGold:
    payload = _mapping(value, "gold response")
    raw_symbols = _mapping(payload.get("symbols"), "gold symbols")
    symbols: list[CmeGoldSymbol] = []
    for symbol in GOLD_SYMBOLS:
        entry = _mapping(raw_symbols.get(symbol), f"gold {symbol} response")
        raw_quote = entry.get("quote")
        quote: CmeGoldQuote | None = None
        if raw_quote is not None:
            data = _mapping(raw_quote, f"gold {symbol} quote")
            quote = CmeGoldQuote(
                quote_code=data.get("quoteCode") or data.get("quote_code"),
                last=data.get("last"),
                change=data.get("change"),
                prior_settle=(
                    data.get("prior_settle")
                    if data.get("prior_settle") is not None
                    else data.get("priorSettle")
                ),
                volume=data.get("volume"),
                updated=_optional_text(data.get("updated")),
            )
        raw_curve = entry.get("term_structure")
        if not isinstance(raw_curve, list):
            raise ValueError(f"gold {symbol} term_structure must be a list.")
        contracts: list[CmeGoldContract] = []
        for item in raw_curve[:CME_MAX_GOLD_CONTRACTS]:
            row = _mapping(item, f"gold {symbol} term structure row")
            contracts.append(
                CmeGoldContract(
                    month=row.get("month"),
                    settle=row.get("settle"),
                    volume=row.get("volume"),
                    open_interest=row.get("open_interest"),
                )
            )
        symbols.append(
            CmeGoldSymbol(
                symbol=symbol,
                product=_optional_text(entry.get("product")),
                quote=quote,
                settlement_trade_date=_optional_text(
                    entry.get("settlement_trade_date")
                ),
                term_structure=tuple(contracts),
                roll_to_next=entry.get("roll_to_next"),
                total_future_volume=entry.get("total_future_volume"),
                total_open_interest=entry.get("total_open_interest"),
            )
        )
    return CmeGold(symbols=tuple(symbols))


def parse_fedwatch_payload(value: object) -> CmeFedwatch:
    payload = _mapping(value, "FedWatch response")
    raw_meetings = payload.get("meetings")
    if not isinstance(raw_meetings, list):
        raise ValueError("FedWatch meetings must be a list.")
    meetings: list[CmeFedMeeting] = []
    for item in raw_meetings:
        row = _mapping(item, "FedWatch meeting")
        raw_probabilities = _mapping(
            row.get("probabilities"), "FedWatch probabilities"
        )
        if not raw_probabilities:
            raise ValueError("FedWatch probabilities must not be empty.")
        if len(raw_probabilities) > 20:
            raise ValueError("FedWatch has too many probability ranges.")
        probabilities = tuple(
            CmeRateProbability(rate_range=label, probability=prob)
            for label, prob in raw_probabilities.items()
        )
        current = _mapping(row.get("current"), "FedWatch current range")
        raw_repricing = row.get("repricing") or {}
        repricing_data = _mapping(raw_repricing, "FedWatch repricing")
        repricing: list[CmeRepricing] = []
        for window in ("1d", "1w", "1m"):
            raw = repricing_data.get(window)
            if raw is None:
                continue
            entry = _mapping(raw, f"FedWatch {window} repricing")
            repricing.append(
                CmeRepricing(
                    window=window,
                    date=_repricing_date(entry.get("date")),
                    expected_target_rate_pct=entry.get(
                        "expected_target_rate_pct"
                    ),
                    change_bp=entry.get("change_bp"),
                )
            )
        meetings.append(
            CmeFedMeeting(
                meeting=row.get("meeting"),
                as_of=row.get("as_of"),
                top_range=current.get("range"),
                top_probability=current.get("probability"),
                probabilities=probabilities,
                expected_target_rate_pct=row.get(
                    "expected_target_rate_pct"
                ),
                repricing=tuple(repricing),
            )
        )
    meetings.sort(key=lambda item: item.meeting)
    if len(meetings) > CME_MAX_MEETINGS:
        meetings = meetings[:CME_MAX_MEETINGS]
    return CmeFedwatch(meetings=tuple(meetings))


def parse_sofr_payload(value: object) -> CmeSofrCurve:
    payload = _mapping(value, "SOFR curve response")
    symbols: list[CmeSofrSymbol] = []
    for symbol in SOFR_SYMBOLS:
        raw_rows = payload.get(symbol)
        if not isinstance(raw_rows, list):
            raise ValueError(f"SOFR {symbol} rows must be a list.")
        contracts: list[CmeSofrContract] = []
        for item in raw_rows[:CME_MAX_SOFR_CONTRACTS]:
            row = _mapping(item, f"SOFR {symbol} contract")
            contracts.append(
                CmeSofrContract(
                    quote_code=row.get("quote_code") or row.get("quoteCode"),
                    expiration_month=_optional_text(
                        row.get("expiration_month")
                        if row.get("expiration_month") is not None
                        else row.get("expirationMonth")
                    ),
                    last=row.get("last"),
                    prior_settle=row.get("prior_settle"),
                    implied_rate_pct=row.get("implied_rate_pct"),
                    volume=row.get("volume"),
                )
            )
        symbols.append(
            CmeSofrSymbol(symbol=symbol, contracts=tuple(contracts))
        )
    return CmeSofrCurve(symbols=tuple(symbols))


__all__ = [
    "parse_fedwatch_payload",
    "parse_gold_payload",
    "parse_sofr_payload",
]
