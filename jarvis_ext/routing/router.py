"""Deterministic phrase router for the focused specialist agents."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

MASTER_AGENT = "master"


@dataclass(frozen=True, slots=True)
class RouteRule:
    phrase: str
    agent: str
    pattern: re.Pattern[str]

    def to_dict(self) -> dict[str, Any]:
        return {"phrase": self.phrase, "agent": self.agent}


@dataclass(frozen=True, slots=True)
class RouteDecision:
    agent: str
    matched_phrase: str | None
    reason: str
    rivals: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["rivals"] = list(self.rivals)
        return data


def _compile(phrase: str) -> re.Pattern[str]:
    words = [re.escape(part) for part in phrase.split()]
    return re.compile(r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)")


def _rule(phrase: str, agent: str) -> RouteRule:
    return RouteRule(phrase=phrase, agent=agent, pattern=_compile(phrase))


ROUTE_RULES: tuple[RouteRule, ...] = (
    _rule("trend", "technical"),
    _rule("trending", "technical"),
    _rule("momentum", "technical"),
    _rule("structure", "technical"),
    _rule("support", "technical"),
    _rule("resistance", "technical"),
    _rule("breakout", "technical"),
    _rule("break out", "technical"),
    _rule("volatility", "technical"),
    _rule("atr", "technical"),
    _rule("adx", "technical"),
    _rule("bollinger", "technical"),
    _rule("price action", "technical"),
    _rule("technical", "technical"),
    _rule("chart", "technical"),
    _rule("moving average", "technical"),
    _rule("rsi", "technical"),
    _rule("macd", "technical"),
    _rule("dollar", "usd_rates"),
    _rule("dxy", "usd_rates"),
    _rule("usd", "usd_rates"),
    _rule("u.s. dollar", "usd_rates"),
    _rule("rates", "usd_rates"),
    _rule("yield", "usd_rates"),
    _rule("yields", "usd_rates"),
    _rule("treasury", "usd_rates"),
    _rule("treasuries", "usd_rates"),
    _rule("10y", "usd_rates"),
    _rule("2y", "usd_rates"),
    _rule("10-year", "usd_rates"),
    _rule("2-year", "usd_rates"),
    _rule("yield curve", "usd_rates"),
    _rule("spread", "usd_rates"),
    _rule("interest rate", "usd_rates"),
    _rule("interest rates", "usd_rates"),
    _rule("fed", "usd_rates"),
    _rule("fomc", "usd_rates"),
    _rule("real yield", "usd_rates"),
    _rule("event", "events"),
    _rule("events", "events"),
    _rule("calendar", "events"),
    _rule("release", "events"),
    _rule("releases", "events"),
    _rule("surprise", "events"),
    _rule("surprises", "events"),
    _rule("cpi", "events"),
    _rule("nfp", "events"),
    _rule("payroll", "events"),
    _rule("payrolls", "events"),
    _rule("jobs report", "events"),
    _rule("blackout", "events"),
    _rule("catalyst", "events"),
    _rule("catalysts", "events"),
    _rule("data release", "events"),
    _rule("news", "news"),
    _rule("headline", "news"),
    _rule("headlines", "news"),
    _rule("weekly news", "news"),
    _rule("regime", "regime"),
    _rule("market regime", "regime"),
    _rule("volatility regime", "regime"),
    _rule("weekly", "regime"),
    _rule("weekly trend", "regime"),
    _rule("weekly momentum", "regime"),
    _rule("weekly alignment", "regime"),
    _rule("4h", "regime"),
    _rule("4h trend", "regime"),
    _rule("4h momentum", "regime"),
    _rule("4h alignment", "regime"),
    _rule("four hour", "regime"),
    _rule("four-hour", "regime"),
    _rule("timeframe", "regime"),
    _rule("timeframes", "regime"),
    _rule("multi-timeframe", "regime"),
    _rule("higher timeframe", "regime"),
    _rule("higher timeframes", "regime"),
    _rule("risk", "risk"),
    _rule("data quality", "risk"),
    _rule("quality", "risk"),
    _rule("missing", "risk"),
    _rule("contradiction", "risk"),
    _rule("contradictions", "risk"),
    _rule("stale", "risk"),
    _rule("warning", "risk"),
    _rule("warnings", "risk"),
    _rule("uncertainty", "risk"),
    _rule("uncertain", "risk"),
    _rule("reliability", "risk"),
    _rule("reliable", "risk"),
    _rule("trust", "risk"),
    _rule("confidence", "risk"),
    _rule("overview", MASTER_AGENT),
    _rule("overall", MASTER_AGENT),
    _rule("big picture", MASTER_AGENT),
    _rule("full picture", MASTER_AGENT),
    _rule("whole picture", MASTER_AGENT),
    _rule("everything", MASTER_AGENT),
    _rule("all views", MASTER_AGENT),
    _rule("master", MASTER_AGENT),
    _rule("full analysis", MASTER_AGENT),
    _rule("complete analysis", MASTER_AGENT),
)


def route_query(text: str | None) -> RouteDecision:
    """Route *text* to one agent using ordered, word-bounded phrase matches."""
    normalized = " ".join(str(text or "").casefold().split())
    if not normalized:
        return RouteDecision(
            agent=MASTER_AGENT,
            matched_phrase=None,
            reason="Empty query falls back to the master agent.",
        )

    matches = [
        (rule, order)
        for order, rule in enumerate(ROUTE_RULES)
        if rule.pattern.search(normalized)
    ]
    if not matches:
        return RouteDecision(
            agent=MASTER_AGENT,
            matched_phrase=None,
            reason="No specialist phrase matched; using the master agent.",
        )

    longest = max(len(rule.phrase) for rule, _order in matches)
    finalists = [
        (rule, order)
        for rule, order in matches
        if len(rule.phrase) == longest
    ]
    agents = {rule.agent for rule, _order in finalists}
    if len(agents) > 1:
        rivals = tuple(
            dict.fromkeys(rule.agent for rule, _order in finalists)
        )
        return RouteDecision(
            agent=MASTER_AGENT,
            matched_phrase=None,
            reason=(
                "Ambiguous match between "
                + ", ".join(rivals)
                + "; using the master agent."
            ),
            rivals=rivals,
        )

    rule = min(finalists, key=lambda item: item[1])[0]
    return RouteDecision(
        agent=rule.agent,
        matched_phrase=rule.phrase,
        reason=f"Matched the {rule.agent} phrase '{rule.phrase}'.",
    )


__all__ = [
    "MASTER_AGENT",
    "ROUTE_RULES",
    "RouteDecision",
    "RouteRule",
    "route_query",
]
