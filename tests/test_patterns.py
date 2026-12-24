"""Design patterns: Factory, Strategy, Template Method."""

import asyncio
import time
from unittest.mock import Mock

import pytest

from src.factories.fetcher_factory import FetcherFactory
from src.fetchers.base_fetcher import BaseFetcher
from src.fetchers.hackernews_fetcher import HackerNewsFetcher
from src.fetchers.rss_fetcher import RSSFetcher
from src.strategies.rate_limit_strategy import (
    NoRateLimit,
    RateLimitStrategy,
    SemaphoreStrategy,
    TokenBucketStrategy,
)


# --------------------------------------------------------------- Factory
def test_factory_creates_by_name(transformer, storage):
    fetcher = FetcherFactory.create("hackernews", transformer, storage, limit=5)
    assert isinstance(fetcher, HackerNewsFetcher)
    assert fetcher.limit == 5
    assert fetcher.transformer is transformer and fetcher.storage is storage


def test_factory_passes_source_specific_options(transformer, storage):
    limiter = SemaphoreStrategy(2)
    rss = FetcherFactory.create(
        "rss", transformer, storage, feed_url="https://x.example/rss", rate_limiter=limiter
    )
    assert isinstance(rss, RSSFetcher)
    assert rss.feed_url == "https://x.example/rss"
    assert rss.rate_limiter is limiter


def test_factory_errors(transformer, storage):
    with pytest.raises(ValueError, match="Unknown fetcher type"):
        FetcherFactory.create("nope", transformer, storage)
    with pytest.raises(ValueError, match="Invalid options"):
        FetcherFactory.create("rss", transformer, storage)  # missing feed_url
    with pytest.raises(ValueError, match="Invalid options"):
        FetcherFactory.create("hackernews", transformer, storage, limt=3)  # typo


def test_factory_create_many(transformer, storage):
    fetchers = FetcherFactory.create_many(
        [{"type": "hackernews", "limit": 3}, {"type": "rss", "feed_url": "https://a.example"}],
        transformer,
        storage,
    )
    assert [type(f) for f in fetchers] == [HackerNewsFetcher, RSSFetcher]


def test_factory_register_extends_without_modification(transformer, storage):
    class DummyFetcher(BaseFetcher):
        async def fetch_articles(self):
            return []

        def get_source_name(self):
            return "dummy"

    FetcherFactory.register("dummy", DummyFetcher)
    try:
        assert "dummy" in FetcherFactory.get_available_types()
        assert isinstance(FetcherFactory.create("dummy", transformer, storage), DummyFetcher)
    finally:
        FetcherFactory.unregister("dummy")
    assert "dummy" not in FetcherFactory.get_available_types()

    with pytest.raises(TypeError):
        FetcherFactory.register("bad", dict)


# --------------------------------------------------------------- Strategy
async def test_semaphore_strategy_limits_concurrency():
    strategy = SemaphoreStrategy(2)
    running = peak = 0

    async def task():
        nonlocal running, peak
        async with strategy:
            running += 1
            peak = max(peak, running)
            await asyncio.sleep(0.05)
            running -= 1

    await asyncio.gather(*(task() for _ in range(6)))
    assert peak == 2


async def test_semaphore_strategy_timing():
    strategy = SemaphoreStrategy(2)
    start = time.perf_counter()
    await asyncio.gather(*(strategy.execute(asyncio.sleep(0.2)) for _ in range(4)))
    assert 0.35 <= time.perf_counter() - start < 0.7  # 2 batches of 0.2 s


async def test_semaphore_releases_on_exception():
    strategy = SemaphoreStrategy(1)
    with pytest.raises(RuntimeError):
        async with strategy:
            raise RuntimeError("boom")
    await asyncio.wait_for(strategy.execute(asyncio.sleep(0)), timeout=1)


async def test_token_bucket_allows_burst_then_throttles():
    strategy = TokenBucketStrategy(rate=5, per=0.5)  # 5 burst, then 1 every 0.1 s
    start = time.perf_counter()
    for _ in range(5):
        await strategy.acquire()
    burst = time.perf_counter() - start
    for _ in range(5):
        await strategy.acquire()
        strategy.release()
    total = time.perf_counter() - start
    assert burst < 0.05
    assert 0.4 <= total < 0.8


async def test_token_bucket_is_safe_under_concurrency():
    strategy = TokenBucketStrategy(rate=4, per=0.4)
    start = time.perf_counter()
    await asyncio.gather(*(strategy.acquire() for _ in range(8)))
    assert time.perf_counter() - start >= 0.35  # 4 instantly, 4 more at 0.1 s each


async def test_no_rate_limit_and_execute():
    async def value():
        return 42

    assert await NoRateLimit().execute(value()) == 42


@pytest.mark.parametrize(
    "factory, error",
    [
        (lambda: SemaphoreStrategy(0), ValueError),
        (lambda: TokenBucketStrategy(0, 1), ValueError),
        (lambda: TokenBucketStrategy(1, 0), ValueError),
        (lambda: RateLimitStrategy(), TypeError),
    ],
)
def test_strategy_validation(factory, error):
    with pytest.raises(error):
        factory()


async def test_strategies_are_interchangeable_in_fetchers(fake_server, transformer, storage):
    for strategy in (NoRateLimit(), SemaphoreStrategy(3), TokenBucketStrategy(100, 1)):
        fetcher = HackerNewsFetcher(
            transformer, storage, rate_limiter=strategy, base_url=f"{fake_server}/v0"
        )
        assert len(await fetcher.fetch_articles()) == 3


# --------------------------------------------------------------- Template Method
async def test_template_method_fetches_then_saves(transformer):
    storage = Mock()

    class Stub(BaseFetcher):
        async def fetch_articles(self):
            return self.transformer.transform_records(
                [{"title": "t", "url": "https://t.example"}], "stub"
            )

        def get_source_name(self):
            return "stub"

    articles = await Stub(transformer, storage).fetch_and_save()
    storage.save.assert_called_once_with(articles, "stub_articles.md")
