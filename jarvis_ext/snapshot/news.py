"""Deterministic news relevance context for the Gold Snapshot."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Sequence

from jarvis_ext.data.news import NewsItem, NewsResult, merge_news_items
from jarvis_ext.snapshot.types import (
    NEWS_CATEGORIES,
    NewsCategory,
    NewsCategoryCoverage,
    NewsContext,
    NewsContextParameters,
)

_OFFICIAL_NEWS_SOURCES = frozenset(
    {
        "Federal Reserve",
        "BLS CPI",
        "BLS Employment",
        "BEA",
    }
)

_CATEGORY_KEYWORDS: dict[NewsCategory, tuple[str, ...]] = {
    "gold": (
        "gold",
        "xau",
        "xauusd",
        "bullion",
        "precious metal",
        "precious metals",
    ),
    "monetary_policy": (
        "federal reserve",
        "fed",
        "fomc",
        "powell",
        "interest rate",
        "rate cut",
        "rate hike",
        "central bank",
        "ecb",
        "boj",
        "bank of england",
    ),
    "inflation": (
        "inflation",
        "cpi",
        "pce",
        "ppi",
        "consumer price",
        "producer price",
        "disinflation",
    ),
    "labor": (
        "jobs report",
        "payrolls",
        "nonfarm payrolls",
        "unemployment",
        "employment",
        "wages",
        "jobless claims",
    ),
    "growth": (
        "gdp",
        "growth",
        "recession",
        "retail sales",
        "pmi",
        "manufacturing",
        "industrial production",
    ),
    "dollar": (
        "dollar",
        "dxy",
        "usd",
        "greenback",
    ),
    "yields": (
        "treasury",
        "yields",
        "bond yields",
        "10-year",
        "2-year",
    ),
    "geopolitics": (
        "war",
        "sanctions",
        "tariff",
        "tariffs",
        "conflict",
        "middle east",
        "russia",
        "ukraine",
        "china",
        "geopolitical",
        "military strike",
    ),
}


def build_news_context(
    news: NewsResult | None,
    *,
    generated_at: str,
    params: NewsContextParameters | None = None,
    unavailable_reason: str | None = None,
) -> NewsContext:
    """Build a deterministic, context-only news summary."""

    resolved = params or NewsContextParameters()
    if news is None:
        warnings = (unavailable_reason,) if unavailable_reason else ()
        return NewsContext(
            available=False,
            items=(),
            categories=(),
            summary=(
                "News context unavailable."
                if unavailable_reason
                else "News context not requested."
            ),
            window_hours=resolved.window_hours,
            provider=None,
            warnings=warnings,
        )
    now = _parse_datetime(generated_at)
    start = now - timedelta(hours=resolved.window_hours)
    end = now + timedelta(hours=1)
    recent: list[tuple[datetime, NewsItem]] = []
    for item in news.items:
        published = _parse_datetime(item.published_at)
        if published < start or published > end:
            continue
        recent.append((published, item))
    recent.sort(
        key=lambda entry: (
            -entry[0].timestamp(),
            entry[1].title.lower(),
            entry[1].url,
        )
    )
    merged = merge_news_items([item for _, item in recent])
    scored: list[
        tuple[int, tuple[NewsCategory, ...], datetime, NewsItem]
    ] = []
    for item in merged:
        score, categories = _score(item)
        if score <= 0 or not categories:
            continue
        scored.append(
            (score, categories, _parse_datetime(item.published_at), item)
        )
    scored.sort(
        key=lambda entry: (
            -entry[0],
            -entry[2].timestamp(),
            entry[3].title.lower(),
            entry[3].url,
        )
    )
    selected = scored[: resolved.max_items]
    category_coverage = _category_coverage(selected)
    categories = tuple(
        coverage.category for coverage in category_coverage
    )
    items = tuple(entry[3] for entry in selected)
    if items:
        multi_source = sum(
            coverage.source_count >= 2 for coverage in category_coverage
        )
        official = any(
            coverage.official_source for coverage in category_coverage
        )
        summary = (
            f"{len(items)} relevant headline(s) in the last "
            f"{resolved.window_hours}h; categories: {', '.join(categories)}. "
            f"Source coverage: {multi_source} of {len(category_coverage)} "
            f"categories from 2+ sources; official source present: "
            f"{'yes' if official else 'no'}. Source counts indicate "
            "corroboration, not truth; syndication can inflate counts."
        )
    else:
        summary = (
            f"No relevant headlines found in the last "
            f"{resolved.window_hours}h."
        )
    return NewsContext(
        available=True,
        items=items,
        categories=categories,
        summary=summary,
        window_hours=resolved.window_hours,
        provider=news.provider,
        warnings=news.warnings,
        category_coverage=category_coverage,
    )


def _category_coverage(
    entries: Sequence[
        tuple[int, tuple[NewsCategory, ...], datetime, NewsItem]
    ],
) -> tuple[NewsCategoryCoverage, ...]:
    headline_counts: dict[NewsCategory, int] = {}
    sources: dict[NewsCategory, set[str]] = {}
    for _, categories, _, item in entries:
        names = {name.strip() for name in item.source_names if name.strip()}
        for category in categories:
            headline_counts[category] = headline_counts.get(category, 0) + 1
            sources.setdefault(category, set()).update(names)
    return tuple(
        NewsCategoryCoverage(
            category=category,
            headline_count=headline_counts[category],
            sources=tuple(
                sorted(sources[category], key=str.casefold)
            ),
            official_source=bool(
                sources[category] & _OFFICIAL_NEWS_SOURCES
            ),
        )
        for category in NEWS_CATEGORIES
        if category in headline_counts
    )


def _score(item: NewsItem) -> tuple[int, tuple[NewsCategory, ...]]:
    title = item.title.lower()
    summary = (item.summary or "").lower()
    scores: dict[NewsCategory, int] = {}
    for category, terms in _CATEGORY_KEYWORDS.items():
        score = 0
        for term in terms:
            pattern = _term_pattern(term)
            if pattern.search(title):
                score += 3
            if pattern.search(summary):
                score += 1
        scores[category] = score
    total = sum(scores.values())
    matched = tuple(
        category for category in NEWS_CATEGORIES if scores[category] > 0
    )
    return total, matched


def _term_pattern(term: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])")


def _parse_datetime(value: str) -> datetime:
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


__all__ = ["build_news_context"]
