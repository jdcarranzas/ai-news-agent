"""Tests for the GitHub Trending source (the Open/Closed proof)."""

from pathlib import Path

import pytest
import pytest_asyncio
from aiohttp import web
from aiohttp.test_utils import TestServer

from src.composition import DEFAULT_SOURCES
from src.factories.fetcher_factory import FetcherFactory
from src.fetchers.base_fetcher import BaseFetcher
from src.fetchers.github_trending_fetcher import GitHubTrendingFetcher
from src.parsers.github_trending_parser import GitHubTrendingParser
from src.strategies.rate_limit_strategy import TokenBucketStrategy

FIXTURE = (Path(__file__).parent / "fixtures" / "github_trending.html").read_text(encoding="utf-8")


@pytest_asyncio.fixture
async def github_server():
    seen_params = []

    async def trending(request):
        seen_params.append(dict(request.query))
        return web.Response(text=FIXTURE, content_type="text/html")

    async def down(_request):
        return web.Response(status=429, text="slow down")

    app = web.Application()
    app.router.add_get("/trending", trending)
    app.router.add_get("/down", down)
    server = TestServer(app)
    await server.start_server()
    try:
        yield str(server.make_url("")).rstrip("/"), seen_params
    finally:
        await server.close()


# --------------------------------------------------------------- parser
def test_parser_extracts_repositories():
    records = GitHubTrendingParser().parse(FIXTURE)

    assert [r["title"] for r in records] == ["octo-org/super-agent", "someone/no-description"]
    first = records[0]
    assert first["url"] == "https://github.com/octo-org/super-agent"
    assert first["score"] == 3890
    assert first["summary"] == (
        "⭐ 59,754 total · +3,890 today · Python · An agent framework & more."
    )
    assert records[1]["summary"] == "⭐ 120 total"
    assert records[1]["score"] == 0


def test_parser_limit_and_empty_page():
    assert len(GitHubTrendingParser().parse(FIXTURE, limit=1)) == 1
    assert GitHubTrendingParser().parse("<html></html>") == []


# --------------------------------------------------------------- fetcher
def test_is_a_base_fetcher_with_polite_default_rate_limit(transformer, storage):
    fetcher = GitHubTrendingFetcher(transformer, storage)
    assert isinstance(fetcher, BaseFetcher)
    assert fetcher.get_source_name() == "github_trending"
    assert isinstance(fetcher.rate_limiter, TokenBucketStrategy)


def test_invalid_period(transformer, storage):
    with pytest.raises(ValueError):
        GitHubTrendingFetcher(transformer, storage, since="yearly")


async def test_fetch_articles(github_server, transformer, storage):
    base, seen = github_server
    fetcher = GitHubTrendingFetcher(transformer, storage, url=f"{base}/trending", since="weekly")
    articles = await fetcher.fetch_articles()

    assert [a.title for a in articles] == ["octo-org/super-agent", "someone/no-description"]
    assert all(a.source == "github_trending" for a in articles)
    assert seen == [{"since": "weekly"}]


async def test_fetch_and_save(github_server, transformer, storage, tmp_articles_dir):
    base, _ = github_server
    fetcher = GitHubTrendingFetcher(transformer, storage, url=f"{base}/trending", limit=1)
    assert len(await fetcher.fetch_and_save()) == 1
    assert (tmp_articles_dir / "github_trending_articles.md").exists()


async def test_http_error_returns_empty(github_server, transformer, storage):
    base, _ = github_server
    fetcher = GitHubTrendingFetcher(transformer, storage, url=f"{base}/down")
    assert await fetcher.fetch_articles() == []


async def test_unexpected_markup_returns_empty(github_server, transformer, storage):
    class EmptyParser(GitHubTrendingParser):
        def parse(self, html, limit=None):
            return []

    base, _ = github_server
    fetcher = GitHubTrendingFetcher(
        transformer, storage, url=f"{base}/trending", parser=EmptyParser()
    )
    assert await fetcher.fetch_articles() == []


# --------------------------------------------------------------- wiring
def test_registered_in_factory_and_default_sources(transformer, storage):
    assert "github" in FetcherFactory.get_available_types()
    assert {"type": "github", "limit": 20} in DEFAULT_SOURCES
    fetcher = FetcherFactory.create("github", transformer, storage, since="monthly")
    assert isinstance(fetcher, GitHubTrendingFetcher) and fetcher.since == "monthly"


@pytest.mark.network
async def test_live_github_trending(transformer, storage):
    articles = await GitHubTrendingFetcher(transformer, storage, limit=5).fetch_articles()
    assert 0 < len(articles) <= 5
    assert all(a.url.startswith("https://github.com/") for a in articles)
