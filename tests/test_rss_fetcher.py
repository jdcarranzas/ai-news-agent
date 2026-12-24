"""Tests for RSSFetcher."""

from datetime import datetime, timezone

import pytest

from src.fetchers.rss_fetcher import RSSFetcher


def _rss(url, transformer, storage, **kwargs) -> RSSFetcher:
    return RSSFetcher(url, transformer, storage, **kwargs)


async def test_parses_valid_entries(fake_server, transformer, storage):
    articles = await _rss(f"{fake_server}/feed.xml", transformer, storage).fetch_articles()

    assert [a.title for a in articles] == ["RSS one", "RSS two (no date)"]
    assert all(a.source == "rss" for a in articles)
    assert articles[0].summary == "Hello & world"
    assert articles[0].published_at == datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


async def test_fetch_and_save(fake_server, transformer, storage, tmp_articles_dir):
    fetcher = _rss(f"{fake_server}/feed.xml", transformer, storage)
    await fetcher.fetch_and_save()
    saved = list(tmp_articles_dir.glob("rss_*_articles.md"))
    assert len(saved) == 1
    assert ":" not in saved[0].name  # host:port sanitised for Windows


@pytest.mark.parametrize("path", ["/broken.xml", "/v0/topstories.json"])
async def test_http_or_parse_error_returns_empty(fake_server, transformer, storage, path):
    """503, or a body that isn't a feed at all -> [] (LSP contract)."""
    assert await _rss(f"{fake_server}{path}", transformer, storage).fetch_articles() == []


def test_source_name(transformer, storage):
    assert _rss("https://hnrss.org/frontpage", transformer, storage).get_source_name() == (
        "rss_hnrss.org"
    )
    named = _rss("https://hnrss.org/frontpage", transformer, storage, name="hn_rss")
    assert named.get_source_name() == "hn_rss"


@pytest.mark.network
async def test_live_rss(transformer, storage):
    articles = await _rss("https://hnrss.org/frontpage", transformer, storage).fetch_articles()
    assert len(articles) > 0
