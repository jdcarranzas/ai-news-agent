"""Liskov Substitution: every fetcher works anywhere a BaseFetcher is expected."""

import pytest

from src.fetchers.base_fetcher import BaseFetcher
from src.fetchers.github_trending_fetcher import GitHubTrendingFetcher
from src.fetchers.hackernews_fetcher import HackerNewsFetcher
from src.fetchers.rss_fetcher import RSSFetcher
from src.models.article import Article

# name -> (builder for a working source, builder for a broken source)
FETCHER_BUILDERS = {
    "hackernews": (
        lambda url, t, s: HackerNewsFetcher(t, s, base_url=f"{url}/v0"),
        lambda url, t, s: HackerNewsFetcher(t, s, base_url=f"{url}/missing"),
    ),
    "rss": (
        lambda url, t, s: RSSFetcher(f"{url}/feed.xml", t, s),
        lambda url, t, s: RSSFetcher(f"{url}/broken.xml", t, s),
    ),
    "github_trending": (
        lambda url, t, s: GitHubTrendingFetcher(t, s, url=f"{url}/github/trending"),
        lambda url, t, s: GitHubTrendingFetcher(t, s, url=f"{url}/missing"),
    ),
}


@pytest.fixture(params=sorted(FETCHER_BUILDERS))
def builders(request):
    return FETCHER_BUILDERS[request.param]


async def test_same_contract_when_source_works(builders, fake_server, transformer, storage):
    fetcher = builders[0](fake_server, transformer, storage)

    assert isinstance(fetcher, BaseFetcher)
    articles = await fetcher.fetch_articles()
    assert isinstance(articles, list) and articles
    assert all(isinstance(a, Article) and a.title and a.url for a in articles)

    name = fetcher.get_source_name()
    assert isinstance(name, str) and name


async def test_same_contract_when_source_fails(builders, fake_server, transformer, storage):
    """A broken source must still return a list (empty), not None or an exception."""
    fetcher = builders[1](fake_server, transformer, storage)
    assert await fetcher.fetch_articles() == []
    assert await fetcher.fetch_and_save() == []


async def test_polymorphic_usage(fake_server, transformer, storage):
    """A function written against BaseFetcher accepts every concrete fetcher."""

    async def count(fetcher: BaseFetcher) -> tuple[str, int]:
        return fetcher.get_source_name(), len(await fetcher.fetch_and_save())

    results = [
        await count(b[0](fake_server, transformer, storage)) for b in FETCHER_BUILDERS.values()
    ]
    assert all(n > 0 for _, n in results)
    assert len({name for name, _ in results}) == len(results)
