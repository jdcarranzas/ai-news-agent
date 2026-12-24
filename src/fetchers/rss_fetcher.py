"""Fetch articles from an RSS/Atom feed."""

from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import urlparse

import aiohttp
import feedparser

from src.fetchers.base_fetcher import BaseFetcher
from src.models.article import Article
from src.storage.base_storage import ArticleStorage
from src.strategies.rate_limit_strategy import RateLimitStrategy
from src.transformers.article_transformer import ArticleTransformer

logger = logging.getLogger(__name__)


class RSSFetcher(BaseFetcher):
    """One RSS/Atom feed.

    Download is async (aiohttp); ``feedparser`` is synchronous so parsing runs
    in a worker thread to keep the event loop free.
    """

    def __init__(
        self,
        feed_url: str,
        transformer: ArticleTransformer,
        storage: ArticleStorage,
        rate_limiter: RateLimitStrategy | None = None,
        *,
        timeout_seconds: float = 15.0,
        name: str | None = None,
    ) -> None:
        super().__init__(transformer, storage, rate_limiter)
        self.feed_url = feed_url
        self.timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self._name = name

    def get_source_name(self) -> str:
        """``rss_<host>`` by default so several feeds don't overwrite each other."""
        if self._name:
            return self._name
        host = urlparse(self.feed_url).netloc or "feed"
        return "rss_" + re.sub(r"[^A-Za-z0-9._-]", "_", host)

    async def fetch_articles(self) -> list[Article]:
        logger.info("📰 Fetching RSS: %s", self.feed_url)
        try:
            raw = await self._download()
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.error("RSS fetch failed for %s: %r", self.feed_url, exc)
            return []

        feed = await asyncio.to_thread(feedparser.parse, raw)
        if feed.get("bozo") and not feed.entries:
            logger.error(
                "RSS feed %s could not be parsed: %r", self.feed_url, feed.get("bozo_exception")
            )
            return []

        articles = self.transformer.transform_rss(feed.entries)
        logger.info("✅ Fetched %d RSS articles from %s", len(articles), self.get_source_name())
        return articles

    async def _download(self) -> bytes:
        async with self.rate_limiter:
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(self.feed_url) as response:
                    response.raise_for_status()
                    return await response.read()
