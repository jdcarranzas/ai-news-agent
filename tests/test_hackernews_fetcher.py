"""Tests for HackerNewsFetcher."""

import time
from datetime import timezone

import pytest

from src.fetchers.base_fetcher import BaseFetcher
from src.fetchers.hackernews_fetcher import HackerNewsFetcher
from src.models.article import Article
from src.strategies.rate_limit_strategy import SemaphoreStrategy


def _hn(base_url, transformer, storage, **kwargs) -> HackerNewsFetcher:
    return HackerNewsFetcher(transformer, storage, base_url=f"{base_url}/v0", **kwargs)


def test_is_a_base_fetcher(transformer, storage):
    fetcher = HackerNewsFetcher(transformer, storage)
    assert isinstance(fetcher, BaseFetcher)
    assert fetcher.get_source_name() == "hackernews"
    assert isinstance(fetcher.rate_limiter, SemaphoreStrategy)
    assert fetcher.rate_limiter.max_concurrent == 10
    assert repr(fetcher) == "HackerNewsFetcher(source='hackernews')"


async def test_fetch_returns_only_valid_articles(fake_server, transformer, storage):
    articles = await _hn(fake_server, transformer, storage, limit=10).fetch_articles()

    # 1, 2, 6 valid; 3 has no url, 4 is null, 5 errors -> skipped
    assert [a.title for a in articles] == ["Story one", "Story two", "Story six"]
    for article in articles:
        assert isinstance(article, Article)
        assert article.source == "hackernews"
        assert article.published_at.tzinfo == timezone.utc


async def test_respects_limit(fake_server, transformer, storage):
    articles = await _hn(fake_server, transformer, storage, limit=1).fetch_articles()
    assert len(articles) == 1


async def test_fetch_is_concurrent(slow_fake_server, transformer, storage):
    """6 items x 0.2 s each would take 1.2 s sequentially."""
    fetcher = _hn(slow_fake_server, transformer, storage, limit=6)
    start = time.perf_counter()
    await fetcher.fetch_articles()
    assert time.perf_counter() - start < 0.8


async def test_injected_rate_limiter_is_used(slow_fake_server, transformer, storage):
    """With one slot the same fetch is forced to be sequential (~1.2 s)."""
    fetcher = _hn(
        slow_fake_server, transformer, storage, limit=6, rate_limiter=SemaphoreStrategy(1)
    )
    start = time.perf_counter()
    await fetcher.fetch_articles()
    assert time.perf_counter() - start >= 1.0


async def test_fetch_and_save_template_method(fake_server, transformer, storage, tmp_articles_dir):
    articles = await _hn(fake_server, transformer, storage, limit=10).fetch_and_save()
    content = (tmp_articles_dir / "hackernews_articles.md").read_text(encoding="utf-8")
    assert f"**Total Articles:** {len(articles)}" in content


async def test_failure_returns_empty_list(fake_server, transformer, storage, tmp_articles_dir):
    """LSP contract: errors are handled internally -> [] (never raise, never None)."""
    fetcher = HackerNewsFetcher(transformer, storage, base_url=f"{fake_server}/missing")
    assert await fetcher.fetch_and_save() == []
    assert not (tmp_articles_dir / "hackernews_articles.md").exists()


@pytest.mark.network
async def test_live_fetch(transformer, storage):
    start = time.perf_counter()
    articles = await HackerNewsFetcher(transformer, storage, limit=10).fetch_articles()
    assert 0 < len(articles) <= 10
    assert time.perf_counter() - start < 5.0
