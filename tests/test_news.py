from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from jarvis_ext.data.news import (
    GDELTNewsProvider,
    NewsError,
    NewsFeed,
    NewsItem,
    NewsResult,
    RSSNewsProvider,
    merge_news_items,
)
from jarvis_ext.tools.news import NewsTool


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _rfc(moment: datetime) -> str:
    return moment.strftime("%a, %d %b %Y %H:%M:%S GMT")


def _rss(
    title: str,
    link: str,
    published: str,
    *,
    summary: str = "",
    guid: str | None = None,
    extra: str = "",
) -> str:
    return (
        "<item>"
        f"<title>{title}</title>"
        f"<link>{link}</link>"
        f"<description><![CDATA[{summary}]]></description>"
        f"<pubDate>{published}</pubDate>"
        f"<guid>{guid or link}</guid>"
        f"{extra}"
        "</item>"
    )


def _rss_document(*items: str) -> bytes:
    body = "".join(items)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0"><channel><title>Example</title>'
        f"{body}</channel></rss>"
    ).encode("utf-8")


def _atom_document(title: str, link: str, updated: str, summary: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom"><title>Example Atom</title>'
        "<entry>"
        f"<title>{title}</title>"
        f'<link rel="alternate" href="{link}"/>'
        f"<updated>{updated}</updated>"
        f"<summary>{summary}</summary>"
        f"<id>{link}</id>"
        "</entry></feed>"
    ).encode("utf-8")


def test_rss_provider_aggregates_rss_and_atom_feeds() -> None:
    now = datetime.now(timezone.utc)
    rss = _rss_document(
        _rss(
            "Gold rises as Fed signals rate cut",
            "https://example.com/gold?utm_source=test",
            _rfc(now - timedelta(hours=1)),
            summary="<p>Bullion &amp; dollar move together.</p>",
            guid="gold-1",
        ),
        _rss(
            "Gold rises as Fed signals rate cut",
            "https://example.com/duplicate",
            _rfc(now - timedelta(hours=2)),
        ),
        _rss(
            "Malformed date",
            "https://example.com/bad-date",
            "not a date",
        ),
    )
    atom = _atom_document(
        "CPI inflation cools",
        "https://example.com/cpi",
        (now - timedelta(hours=3)).isoformat(),
        "Consumer prices rose less than expected.",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://example.com/rss":
            return httpx.Response(200, content=b"\xef\xbb\xbf" + rss)
        if url == "https://example.com/atom":
            return httpx.Response(200, content=atom)
        return httpx.Response(500)

    provider = RSSNewsProvider(
        feeds=(
            NewsFeed("Feed A", "https://example.com/rss"),
            NewsFeed("Feed B", "https://example.com/atom"),
            NewsFeed("Feed C", "https://example.com/fail"),
        ),
        client=_client(handler),
    )

    result = provider.headlines(hours=24, limit=10)

    assert result.provider == "rss_news"
    assert [item.title for item in result.items] == [
        "Gold rises as Fed signals rate cut",
        "CPI inflation cools",
    ]
    assert result.items[0].url == "https://example.com/gold"
    assert result.items[0].summary == "Bullion & dollar move together."
    assert result.items[1].source == "Feed B"
    assert any("skipped 1 malformed" in warning for warning in result.warnings)
    assert any("Feed C: returned HTTP 500" in warning for warning in result.warnings)


def _item(
    title: str,
    url: str,
    source: str,
    *,
    published_at: str = "2026-12-04T10:00:00+00:00",
) -> NewsItem:
    return NewsItem(
        item_id=url,
        title=title,
        url=url,
        source=source,
        published_at=published_at,
        fetched_at="2026-12-04T12:00:00+00:00",
    )


def test_merge_news_items_preserves_sources_for_exact_duplicates() -> None:
    first = _item(
        "Gold rises as Fed signals rate cut",
        "https://example.com/gold?utm_source=test",
        "Feed B",
    )
    second = _item(
        "Gold rises as Fed signals rate cut",
        "https://example.com/duplicate",
        "Feed A",
    )

    merged = merge_news_items((first, second))

    assert len(merged) == 1
    assert merged[0].source == "Feed B"
    assert merged[0].source_names == ("Feed A", "Feed B")
    assert merged[0].source_count == 2


def test_news_item_source_names_fall_back_to_primary_source() -> None:
    item = _item("Gold steady", "https://example.com/gold", "Forexlive")

    assert item.source_names == ("Forexlive",)
    assert item.source_count == 1


def test_merge_news_items_tolerates_padded_primary_source() -> None:
    first = _item(
        "Gold rises as Fed signals rate cut",
        "https://example.com/gold",
        " Feed B ",
    )
    second = _item(
        "Gold rises as Fed signals rate cut",
        "https://example.com/gold-copy",
        "Feed A",
    )

    merged = merge_news_items((first, second))

    assert len(merged) == 1
    assert merged[0].source_names == ("Feed A", "Feed B")


def test_news_item_rejects_invalid_sources() -> None:
    with pytest.raises(ValueError, match="unique"):
        NewsItem(
            item_id="gold",
            title="Gold steady",
            url="https://example.com/gold",
            source="Feed A",
            published_at="2026-12-04T10:00:00+00:00",
            sources=("Feed A", "Feed A"),
        )
    with pytest.raises(ValueError, match="included"):
        NewsItem(
            item_id="gold",
            title="Gold steady",
            url="https://example.com/gold",
            source="Feed A",
            published_at="2026-12-04T10:00:00+00:00",
            sources=("Feed B",),
        )


def test_rss_provider_parses_rss_1_0_rdf() -> None:
    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"'
        ' xmlns="http://purl.org/rss/1.0/"'
        ' xmlns:dc="http://purl.org/dc/elements/1.1/">'
        "<channel><title>Example RSS 1.0</title>"
        "<link>https://example.com/</link></channel>"
        '<item rdf:about="https://example.com/gold-rdf">'
        "<title>Gold gains on softer dollar</title>"
        "<link>https://example.com/gold-rdf</link>"
        f"<dc:date>{stamp}</dc:date>"
        "<description>Bullion rose.</description>"
        "</item></rdf:RDF>"
    ).encode("utf-8")
    provider = RSSNewsProvider(
        feeds=(NewsFeed("Feed A", "https://example.com/rdf"),),
        client=_client(lambda request: httpx.Response(200, content=document)),
    )

    result = provider.headlines(hours=24, limit=10)

    assert [item.title for item in result.items] == [
        "Gold gains on softer dollar"
    ]
    assert result.items[0].summary == "Bullion rose."


def test_rss_provider_default_client_follows_redirects() -> None:
    provider = RSSNewsProvider(
        feeds=(NewsFeed("Feed A", "https://example.com/a"),),
    )
    try:
        assert provider._client.follow_redirects is True
    finally:
        provider.close()


def test_rss_provider_sanitizes_title_markup() -> None:
    now = datetime.now(timezone.utc)
    document = _rss_document(
        _rss(
            "Gold &amp; silver &lt;b&gt;rallies&lt;/b&gt;",
            "https://example.com/gold",
            _rfc(now - timedelta(hours=1)),
        ),
    )
    provider = RSSNewsProvider(
        feeds=(NewsFeed("Feed A", "https://example.com/a"),),
        client=_client(lambda request: httpx.Response(200, content=document)),
    )

    result = provider.headlines(hours=24, limit=10)

    assert result.items[0].title == "Gold & silver rallies"


def test_rss_provider_raises_when_all_feeds_fail() -> None:
    provider = RSSNewsProvider(
        feeds=(NewsFeed("Feed A", "https://example.com/a"),),
        client=_client(lambda request: httpx.Response(503)),
    )

    with pytest.raises(NewsError, match="all configured news feeds failed"):
        provider.headlines()


def test_rss_provider_rejects_invalid_xml() -> None:
    provider = RSSNewsProvider(
        feeds=(NewsFeed("Feed A", "https://example.com/a"),),
        client=_client(
            lambda request: httpx.Response(200, content=b"<not-xml")
        ),
    )

    with pytest.raises(NewsError, match="all configured news feeds failed"):
        provider.headlines()


def test_rss_provider_filters_old_items() -> None:
    now = datetime.now(timezone.utc)
    document = _rss_document(
        _rss(
            "Old gold story",
            "https://example.com/old",
            _rfc(now - timedelta(hours=48)),
        ),
        _rss(
            "New gold story",
            "https://example.com/new",
            _rfc(now - timedelta(hours=1)),
        ),
    )
    provider = RSSNewsProvider(
        feeds=(NewsFeed("Feed A", "https://example.com/a"),),
        client=_client(lambda request: httpx.Response(200, content=document)),
    )

    result = provider.headlines(hours=24, limit=10)

    assert [item.title for item in result.items] == ["New gold story"]


def test_gdelt_provider_parses_articles() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["query"] == "gold"
        return httpx.Response(
            200,
            json={
                "articles": [
                    {
                        "title": "Gold gains as dollar slips",
                        "url": "https://example.com/gdelt-gold",
                        "seendate": "20261204T100000Z",
                        "domain": "example.com",
                    }
                ]
            },
        )

    provider = GDELTNewsProvider(client=_client(handler))
    result = provider.headlines(hours=24, limit=10)

    assert result.provider == "gdelt_news"
    assert len(result.items) == 1
    assert result.items[0].published_at == "2026-12-04T10:00:00+00:00"
    assert result.items[0].source == "example.com"


def test_gdelt_provider_reports_rate_limit() -> None:
    provider = GDELTNewsProvider(
        client=_client(lambda request: httpx.Response(429))
    )

    with pytest.raises(NewsError, match="rate limit"):
        provider.headlines()


def test_news_tool_reports_source_provenance_metadata() -> None:
    class _Provider:
        name = "fake_news"

        def headlines(self, *, hours: int = 24, limit: int = 50) -> NewsResult:
            return NewsResult(
                items=tuple(
                    merge_news_items(
                        (
                            _item(
                                "Gold rises as Fed signals rate cut",
                                "https://example.com/gold",
                                "BLS CPI",
                            ),
                            _item(
                                "Gold rises as Fed signals rate cut",
                                "https://example.com/gold-copy",
                                "Forexlive",
                            ),
                        )
                    )
                ),
                provider=self.name,
            )

    result = NewsTool(provider=_Provider()).execute(action="headlines")

    assert result.success is True
    assert result.metadata["sources"] == ["BLS CPI", "Forexlive"]
    assert result.metadata["source_count"] == 2
    assert result.metadata["multi_source_items"] == 1
    assert result.metadata["official_source"] is True
    payload = json.loads(result.content)
    assert payload["items"][0]["sources"] == ["BLS CPI", "Forexlive"]
