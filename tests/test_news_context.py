from __future__ import annotations

from jarvis_ext.data.news import NewsItem, NewsResult
from jarvis_ext.snapshot.news import build_news_context
from jarvis_ext.snapshot.types import NewsContextParameters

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
    assert "2 relevant headline(s)" in context.summary


def test_build_news_context_keeps_empty_news_available() -> None:
    context = build_news_context(
        NewsResult(items=(), provider="fake_news"),
        generated_at=_NOW,
    )

    assert context.available is True
    assert context.items == ()
    assert context.categories == ()
    assert "No relevant headlines" in context.summary


def test_build_news_context_not_requested_is_not_a_warning() -> None:
    context = build_news_context(None, generated_at=_NOW)

    assert context.available is False
    assert context.items == ()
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
    assert context.summary == "News context unavailable."
    assert context.warnings == (
        "News context unavailable: feed failed.",
    )
