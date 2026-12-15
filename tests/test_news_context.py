from __future__ import annotations

import pytest

from jarvis_ext.data.news import NewsItem, NewsResult
from jarvis_ext.snapshot.news import build_news_context
from jarvis_ext.snapshot.types import (
    NewsCategoryCoverage,
    NewsContext,
    NewsContextParameters,
)

_NOW = "2026-12-04T12:00:00+00:00"


def _item(
    title: str,
    published_at: str,
    *,
    url: str | None = None,
    summary: str | None = None,
    source: str = "Example",
) -> NewsItem:
    slug = title.lower().replace(" ", "-")
    return NewsItem(
        item_id=slug,
        title=title,
        url=url or f"https://example.com/{slug}",
        source=source,
        published_at=published_at,
        summary=summary,
        fetched_at=_NOW,
    )


def test_build_news_context_filters_scores_and_dedupes() -> None:
    news = NewsResult(
        items=(
            _item(
                "Gold rallies as Fed signals rate cut",
                "2026-12-04T11:00:00+00:00",
                summary="The dollar falls as bullion demand rises.",
            ),
            _item(
                "Gold rallies as Fed signals rate cut",
                "2026-12-04T10:00:00+00:00",
                url="https://example.com/duplicate",
                source="Other Feed",
            ),
            _item(
                "Company earnings beat expectations",
                "2026-12-04T11:30:00+00:00",
            ),
            _item(
                "CPI inflation slows",
                "2026-12-04T09:00:00+00:00",
            ),
            _item(
                "Gold story from yesterday",
                "2026-12-03T09:00:00+00:00",
            ),
        ),
        provider="fake_news",
    )

    context = build_news_context(
        news,
        generated_at=_NOW,
        params=NewsContextParameters(window_hours=24, max_items=2),
    )

    assert context.available is True
    assert context.provider == "fake_news"
    assert [item.title for item in context.items] == [
        "Gold rallies as Fed signals rate cut",
        "CPI inflation slows",
    ]
    assert context.categories == (
        "gold",
        "monetary_policy",
        "inflation",
        "dollar",
    )
    assert context.items[0].source_names == ("Example", "Other Feed")
    assert [
        (
            coverage.category,
            coverage.headline_count,
            coverage.source_count,
            coverage.multi_source,
        )
        for coverage in context.category_coverage
    ] == [
        ("gold", 1, 2, True),
        ("monetary_policy", 1, 2, True),
        ("inflation", 1, 1, False),
        ("dollar", 1, 2, True),
    ]
    assert context.multi_source_categories == 3
    assert context.official_source is False
    assert "2 relevant headline(s)" in context.summary
    assert "3 of 4 categories from 2+ sources" in context.summary
    assert "not truth" in context.summary


def test_build_news_context_flags_official_sources() -> None:
    news = NewsResult(
        items=(
            _item(
                "CPI inflation slows",
                "2026-12-04T11:00:00+00:00",
                source="BLS CPI",
            ),
            _item(
                "Inflation cools in Canada",
                "2026-12-04T10:00:00+00:00",
                source="Forexlive",
            ),
        ),
        provider="fake_news",
    )

    context = build_news_context(news, generated_at=_NOW)

    coverage = {
        item.category: item for item in context.category_coverage
    }
    assert coverage["inflation"].headline_count == 2
    assert coverage["inflation"].sources == ("BLS CPI", "Forexlive")
    assert coverage["inflation"].multi_source is True
    assert coverage["inflation"].official_source is True
    assert context.multi_source_categories == 1
    assert context.official_source is True
    assert "official source present: yes" in context.summary


def test_build_news_context_keeps_empty_news_available() -> None:
    context = build_news_context(
        NewsResult(items=(), provider="fake_news"),
        generated_at=_NOW,
    )

    assert context.available is True
    assert context.items == ()
    assert context.categories == ()
    assert context.category_coverage == ()
    assert "No relevant headlines" in context.summary
    assert "not truth" in context.summary


def test_build_news_context_not_requested_is_not_a_warning() -> None:
    context = build_news_context(None, generated_at=_NOW)

    assert context.available is False
    assert context.items == ()
    assert context.category_coverage == ()
    assert context.summary == "News context not requested."
    assert context.warnings == ()


def test_build_news_context_marks_unavailable_news() -> None:
    context = build_news_context(
        None,
        generated_at=_NOW,
        unavailable_reason="News context unavailable: feed failed.",
    )

    assert context.available is False
    assert context.items == ()
    assert context.category_coverage == ()
    assert context.summary == "News context unavailable."
    assert context.warnings == (
        "News context unavailable: feed failed.",
    )


def test_news_context_rejects_coverage_outside_categories() -> None:
    with pytest.raises(ValueError, match="included"):
        NewsContext(
            available=True,
            items=(),
            categories=(),
            summary="No news.",
            window_hours=24,
            category_coverage=(
                NewsCategoryCoverage(
                    category="gold",
                    headline_count=1,
                    sources=("Example",),
                ),
            ),
        )


def test_news_context_rejects_coverage_when_unavailable() -> None:
    with pytest.raises(ValueError, match="unavailable"):
        NewsContext(
            available=False,
            items=(),
            categories=("gold",),
            summary="News context unavailable.",
            window_hours=24,
            category_coverage=(
                NewsCategoryCoverage(
                    category="gold",
                    headline_count=1,
                    sources=("Example",),
                ),
            ),
        )


def test_news_coverage_rejects_mismatched_multi_source_flag() -> None:
    with pytest.raises(ValueError, match="multi_source"):
        NewsCategoryCoverage(
            category="gold",
            headline_count=1,
            sources=("Example", "Other"),
        )
    with pytest.raises(ValueError, match="multi_source"):
        NewsCategoryCoverage(
            category="gold",
            headline_count=1,
            sources=("Example",),
            multi_source=True,
        )
