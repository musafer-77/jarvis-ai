"""Provider-neutral news-headline adapters."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any, Protocol, Sequence
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx

from jarvis_ext.data.price import utc_now

_USER_AGENT = "JARVIS/0.1 (local research)"
_MAX_RESPONSE_BYTES = 5_000_000
_MAX_TITLE = 300
_MAX_SUMMARY = 500
_ATOM = "{http://www.w3.org/2005/Atom}"
_DC_DATE = "{http://purl.org/dc/elements/1.1/}date"
_CONTENT_ENCODED = "{http://purl.org/rss/1.0/modules/content/}encoded"
_TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid")

_OFFICIAL_RSS_FEEDS = (
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_monetary.xml"),
    ("BLS CPI", "https://www.bls.gov/feed/cpi.rss"),
    ("BLS Employment", "https://www.bls.gov/feed/empsit.rss"),
    ("BEA", "https://apps.bea.gov/rss/rss.xml"),
)

_OTHER_RSS_FEEDS = (
    ("CNBC Economy", "https://www.cnbc.com/id/20910258/device/rss/rss.html"),
    ("Forexlive", "https://www.forexlive.com/feed/news"),
)

DEFAULT_RSS_FEEDS = _OFFICIAL_RSS_FEEDS + _OTHER_RSS_FEEDS

OFFICIAL_NEWS_SOURCES = frozenset(
    name for name, _ in _OFFICIAL_RSS_FEEDS
)


class NewsError(RuntimeError):
    """A news-provider error."""


@dataclass(frozen=True, slots=True)
class NewsFeed:
    name: str
    url: str

    def __post_init__(self) -> None:
        if not _required_text(self.name):
            raise ValueError("news feed name must be a non-empty string.")
        if _clean_url(self.url) is None:
            raise ValueError("news feed url must be an absolute HTTP(S) URL.")


@dataclass(frozen=True, slots=True)
class NewsItem:
    item_id: str
    title: str
    url: str
    source: str
    published_at: str
    summary: str | None = None
    fetched_at: str | None = None
    sources: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _required_text(self.item_id):
            raise ValueError("news item_id must be a non-empty string.")
        if not _required_text(self.title):
            raise ValueError("news title must be a non-empty string.")
        if not _required_text(self.source):
            raise ValueError("news source must be a non-empty string.")
        if _clean_url(self.url) is None:
            raise ValueError("news url must be an absolute HTTP(S) URL.")
        if _parse_datetime(self.published_at) is None:
            raise ValueError("news published_at must be a valid timestamp.")
        if self.summary is not None and not isinstance(self.summary, str):
            raise ValueError("news summary must be text or null.")
        if self.fetched_at is not None and _parse_datetime(self.fetched_at) is None:
            raise ValueError("news fetched_at must be a valid timestamp.")
        if not isinstance(self.sources, tuple):
            raise ValueError("news item sources must be a tuple.")
        if any(
            not isinstance(source, str) or not source.strip()
            for source in self.sources
        ):
            raise ValueError("news item sources must be non-empty strings.")
        if any(source != source.strip() for source in self.sources):
            raise ValueError("news item sources must not have surrounding whitespace.")
        if len(set(self.sources)) != len(self.sources):
            raise ValueError("news item sources must be unique.")
        if self.sources and self.source.strip() not in self.sources:
            raise ValueError("news item source must be included in sources.")

    @property
    def source_names(self) -> tuple[str, ...]:
        return self.sources or (self.source,)

    @property
    def source_count(self) -> int:
        return len(self.source_names)


@dataclass(frozen=True, slots=True)
class NewsResult:
    items: tuple[NewsItem, ...]
    warnings: tuple[str, ...] = ()
    provider: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.items, tuple):
            raise ValueError("news items must be a tuple.")
        if not isinstance(self.warnings, tuple):
            raise ValueError("news warnings must be a tuple.")
        if self.provider is not None and not isinstance(self.provider, str):
            raise ValueError("news provider must be text or null.")


class NewsProvider(Protocol):
    name: str

    def headlines(self, *, hours: int = 24, limit: int = 50) -> NewsResult: ...

    def health(self) -> bool: ...


class RSSNewsProvider:
    """Aggregate recent headlines from public RSS and Atom feeds."""

    name = "rss_news"

    def __init__(
        self,
        feeds: Sequence[NewsFeed] | None = None,
        *,
        client: httpx.Client | None = None,
        timeout: float = 6.0,
    ) -> None:
        resolved = tuple(feeds) if feeds is not None else _default_feeds()
        if not resolved:
            raise ValueError("at least one news feed is required.")
        self._feeds = resolved
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "RSSNewsProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def headlines(self, *, hours: int = 24, limit: int = 50) -> NewsResult:
        horizon = _bounded_int(hours, "hours", 1, 24 * 30)
        max_items = _bounded_int(limit, "limit", 1, 50)
        now = datetime.now(timezone.utc)
        start = now - timedelta(hours=horizon)
        end = now + timedelta(hours=1)
        items: list[NewsItem] = []
        warnings: list[str] = []
        successes = 0
        for feed in self._feeds:
            try:
                feed_items, feed_warnings = self._fetch_feed(feed)
            except NewsError as exc:
                warnings.append(f"{feed.name}: {exc}")
                continue
            successes += 1
            items.extend(feed_items)
            warnings.extend(feed_warnings)
        if successes == 0:
            raise NewsError("all configured news feeds failed.")
        recent = [
            item
            for item in items
            if start <= _moment(item.published_at) <= end
        ]
        recent.sort(key=lambda item: item.published_at, reverse=True)
        selected = merge_news_items(recent)
        return NewsResult(
            items=tuple(selected[:max_items]),
            warnings=tuple(warnings),
            provider=self.name,
        )

    def health(self) -> bool:
        try:
            self.headlines(hours=24, limit=5)
        except (NewsError, ValueError):
            return False
        return True

    def _fetch_feed(self, feed: NewsFeed) -> tuple[list[NewsItem], list[str]]:
        try:
            response = self._client.get(feed.url)
        except httpx.TimeoutException:
            raise NewsError("did not answer in time.") from None
        except httpx.HTTPError:
            raise NewsError("could not be reached.") from None
        if response.status_code != 200:
            raise NewsError(f"returned HTTP {response.status_code}.")
        if len(response.content) > _MAX_RESPONSE_BYTES:
            raise NewsError("returned an oversized response.")
        try:
            root = ET.fromstring(response.content)
        except ET.ParseError:
            raise NewsError("returned invalid XML.") from None
        local = _local_name(root.tag)
        if local == "feed":
            rows = root.findall(f"{_ATOM}entry")
            parser = _atom_item
        elif local in ("rss", "rdf"):
            channel = _first_child(root, "channel")
            if channel is None:
                raise NewsError("returned no RSS channel.")
            rows = [
                child for child in channel if _local_name(child.tag) == "item"
            ]
            if local == "rdf":
                rows.extend(
                    child
                    for child in root
                    if _local_name(child.tag) == "item"
                )
            parser = _rss_item
        else:
            raise NewsError("returned an unsupported feed format.")
        items: list[NewsItem] = []
        skipped = 0
        for row in rows:
            item = parser(row, feed)
            if item is None:
                skipped += 1
                continue
            items.append(item)
        warnings: list[str] = []
        if skipped:
            warnings.append(f"{feed.name}: skipped {skipped} malformed item(s).")
        if rows and not items:
            raise NewsError("returned no usable items.")
        return items, warnings


class GDELTNewsProvider:
    """Optional GDELT DOC 2.0 headline provider."""

    name = "gdelt_news"

    def __init__(
        self,
        query: str = "gold",
        *,
        client: httpx.Client | None = None,
        timeout: float = 15.0,
    ) -> None:
        if not _required_text(query):
            raise ValueError("GDELT query must be a non-empty string.")
        self._query = query
        self._owns_client = client is None
        self._client = client or httpx.Client(
            timeout=timeout,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "GDELTNewsProvider":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()

    def headlines(self, *, hours: int = 24, limit: int = 50) -> NewsResult:
        horizon = _bounded_int(hours, "hours", 1, 24 * 30)
        max_items = _bounded_int(limit, "limit", 1, 50)
        params = {
            "query": self._query,
            "mode": "artlist",
            "format": "json",
            "maxrecords": str(max_items),
            "timespan": f"{horizon}h",
            "sort": "hybridrel",
        }
        try:
            response = self._client.get(
                "https://api.gdeltproject.org/api/v2/doc/doc", params=params
            )
        except httpx.TimeoutException:
            raise NewsError("GDELT did not answer in time.") from None
        except httpx.HTTPError:
            raise NewsError("GDELT could not be reached.") from None
        if response.status_code == 429:
            raise NewsError("GDELT rate limit reached (HTTP 429).")
        if response.status_code != 200:
            raise NewsError(f"GDELT returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError:
            raise NewsError("GDELT returned a non-JSON response.") from None
        if not isinstance(payload, dict):
            raise NewsError("GDELT returned an unexpected response shape.")
        rows = payload.get("articles")
        if not isinstance(rows, list):
            raise NewsError("GDELT returned no articles list.")
        items: list[NewsItem] = []
        skipped = 0
        for row in rows:
            item = _gdelt_item(row)
            if item is None:
                skipped += 1
                continue
            items.append(item)
        warnings: tuple[str, ...] = ()
        if skipped:
            warnings = (f"GDELT: skipped {skipped} malformed item(s).",)
        if rows and not items:
            raise NewsError("GDELT returned no usable articles.")
        return NewsResult(
            items=tuple(merge_news_items(items)[:max_items]),
            warnings=warnings,
            provider=self.name,
        )

    def health(self) -> bool:
        try:
            self.headlines(hours=24, limit=1)
        except (NewsError, ValueError):
            return False
        return True


def _default_feeds() -> tuple[NewsFeed, ...]:
    return tuple(NewsFeed(name, url) for name, url in DEFAULT_RSS_FEEDS)


def _rss_item(row: Any, feed: NewsFeed) -> NewsItem | None:
    title = _plain_text(_first_text(row, ("title",)), _MAX_TITLE)
    link = _first_text(row, ("link", "guid"))
    published = _parse_datetime(_first_text(row, ("pubDate", _DC_DATE)))
    if title is None or link is None or published is None:
        return None
    url = _absolute_url(feed.url, link)
    if url is None:
        return None
    summary = _plain_text(
        _first_text(row, ("description", _CONTENT_ENCODED)), _MAX_SUMMARY
    )
    item_id = _first_text(row, ("guid",)) or url
    return _news_item(
        item_id=item_id,
        title=title,
        url=url,
        source=feed.name,
        published_at=published,
        summary=summary,
    )


def _atom_item(row: Any, feed: NewsFeed) -> NewsItem | None:
    title = _plain_text(
        _first_text(row, (f"{_ATOM}title", "title")), _MAX_TITLE
    )
    link = _atom_link(row)
    published = _parse_datetime(
        _first_text(row, (f"{_ATOM}published", f"{_ATOM}updated"))
    )
    if title is None or link is None or published is None:
        return None
    url = _absolute_url(feed.url, link)
    if url is None:
        return None
    summary = _plain_text(
        _first_text(row, (f"{_ATOM}summary", f"{_ATOM}content")), _MAX_SUMMARY
    )
    item_id = _first_text(row, (f"{_ATOM}id",)) or url
    return _news_item(
        item_id=item_id,
        title=title,
        url=url,
        source=feed.name,
        published_at=published,
        summary=summary,
    )


def _gdelt_item(row: object) -> NewsItem | None:
    if not isinstance(row, dict):
        return None
    title = _plain_text(row.get("title"), _MAX_TITLE)
    url = _clean_url(row.get("url"))
    published = _gdelt_datetime(row.get("seendate"))
    if title is None or url is None or published is None:
        return None
    source = _text(row.get("domain"), 120) or "GDELT"
    return _news_item(
        item_id=url,
        title=title,
        url=url,
        source=source,
        published_at=published,
        summary=None,
    )


def _news_item(
    *,
    item_id: str,
    title: str,
    url: str,
    source: str,
    published_at: str,
    summary: str | None,
) -> NewsItem | None:
    try:
        return NewsItem(
            item_id=item_id,
            title=title,
            url=url,
            source=source,
            published_at=published_at,
            summary=summary,
            fetched_at=utc_now(),
        )
    except ValueError:
        return None


def _atom_link(row: Any) -> str | None:
    links = [
        child for child in row if _local_name(child.tag) == "link"
    ]
    for link in links:
        href = _text(link.get("href"), 2000)
        if href is None:
            continue
        if link.get("rel") in (None, "alternate"):
            return href
    for link in links:
        href = _text(link.get("href"), 2000)
        if href is not None:
            return href
    return None


def _first_text(row: Any, tags: Sequence[str]) -> str | None:
    for tag in tags:
        value = row.findtext(tag)
        if value is not None and value.strip():
            return value
    wanted = {_local_name(tag) for tag in tags}
    for child in row:
        if _local_name(child.tag) not in wanted:
            continue
        value = child.text
        if value is not None and value.strip():
            return value
    return None


def _first_child(row: Any, name: str) -> Any | None:
    for child in row:
        if _local_name(child.tag) == name:
            return child
    return None


def merge_news_items(items: Sequence[NewsItem]) -> list[NewsItem]:
    """Merge exact duplicate headlines while preserving every source name."""

    seen_urls: dict[str, int] = {}
    seen_titles: dict[str, int] = {}
    result: list[NewsItem] = []
    for item in items:
        url_key = _clean_url(item.url) or item.url
        title_key = news_title_key(item.title)
        index = seen_urls.get(url_key)
        if index is None:
            index = seen_titles.get(title_key)
        if index is not None:
            current = result[index]
            names = {
                name.strip()
                for name in (*current.source_names, *item.source_names)
                if name.strip()
            }
            ordered = tuple(sorted(names, key=str.casefold))
            if ordered != current.source_names:
                result[index] = replace(current, sources=ordered)
            seen_urls[url_key] = index
            seen_titles[title_key] = index
            continue
        seen_urls[url_key] = len(result)
        seen_titles[title_key] = len(result)
        result.append(item)
    return result


def news_title_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _clean_url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    parsed = urlparse(text)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return None
    query = [
        (key, item)
        for key, item in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.lower().startswith(_TRACKING_PREFIXES)
    ]
    path = parsed.path.rstrip("/") or "/"
    return urlunparse(
        (
            parsed.scheme.lower(),
            parsed.netloc.lower(),
            path,
            "",
            urlencode(query),
            "",
        )
    )


def _absolute_url(base: str, value: str) -> str | None:
    return _clean_url(urljoin(base, value))


def _parse_datetime(value: object) -> str | None:
    text = _text(value, 120)
    if text is None:
        return None
    moment: datetime | None = None
    try:
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        moment = None
    if moment is None:
        candidate = text.replace("Z", "+00:00")
        try:
            moment = datetime.fromisoformat(candidate)
        except ValueError:
            moment = None
    if moment is None:
        for fmt in ("%Y%m%dT%H%M%SZ", "%Y-%m-%d %H:%M:%S"):
            try:
                moment = datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
                break
            except ValueError:
                continue
    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    if moment.year < 2000 or moment.year > 2100:
        return None
    return moment.isoformat(timespec="seconds")


def _gdelt_datetime(value: object) -> str | None:
    text = _text(value, 40)
    if text is None:
        return None
    try:
        moment = datetime.strptime(text, "%Y%m%dT%H%M%SZ").replace(
            tzinfo=timezone.utc
        )
    except ValueError:
        return None
    return moment.isoformat(timespec="seconds")


def _moment(value: str) -> datetime:
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def text(self) -> str:
        return " ".join("".join(self._parts).split())


def _plain_text(value: object, limit: int) -> str | None:
    text = _text(value, limit * 4)
    if text is None:
        return None
    parser = _TextExtractor()
    try:
        parser.feed(html.unescape(text))
        parser.close()
        cleaned = parser.text()
    except Exception:
        cleaned = html.unescape(re.sub(r"<[^>]+>", " ", text))
        cleaned = " ".join(cleaned.split())
    if not cleaned:
        return None
    return cleaned[:limit]


def _text(value: object, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text[:limit] if text else None


def _required_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _bounded_int(value: int, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer.")
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}.")
    return value


__all__ = [
    "DEFAULT_RSS_FEEDS",
    "GDELTNewsProvider",
    "NewsError",
    "NewsFeed",
    "NewsItem",
    "NewsProvider",
    "NewsResult",
    "OFFICIAL_NEWS_SOURCES",
    "RSSNewsProvider",
    "merge_news_items",
    "news_title_key",
]
