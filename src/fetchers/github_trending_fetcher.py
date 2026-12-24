"""Fetch trending repositories from GitHub.

Added in Milestone 2 as the Open/Closed proof: a brand-new source built only
by *extending* BaseFetcher — no existing fetcher, transformer or storage was
modified to support it.
"""

from __future__ import annotations

import asyncio
import logging

import aiohttp

from src.fetchers.base_fetcher import BaseFetcher
from src.models.article import Article
from src.parsers.github_trending_parser import GitHubTrendingParser
from src.storage.base_storage import ArticleStorage
from src.strategies.rate_limit_strategy import RateLimitStrategy, TokenBucketStrategy
from src.transformers.article_transformer import ArticleTransformer

logger = logging.getLogger(__name__)

VALID_PERIODS = ("daily", "weekly", "monthly")


class GitHubTrendingFetcher(BaseFetcher):
    """Trending repositories (https://github.com/trending), one Article per repo.

    ``score`` is the number of stars gained in the selected period.
    """

    URL = "https://github.com/trending"
    HEADERS = {"User-Agent": "AIUpskillProject-news-fetcher/1.0", "Accept-Language": "en"}

    def __init__(
        self,
        transformer: ArticleTransformer,
        storage: ArticleStorage,
        rate_limiter: RateLimitStrategy | None = None,
        *,
        limit: int = 20,
        since: str = "daily",
        timeout_seconds: float = 15.0,
        url: str | None = None,
        parser: GitHubTrendingParser | None = None,
    ) -> None:
        if since not in VALID_PERIODS:
            raise ValueError(f"since must be one of {VALID_PERIODS}")
        # Scraping a website: be polite, at most 10 requests per minute.
        super().__init__(transformer, storage, rate_limiter or TokenBucketStrategy(10, 60))
        self.limit = limit
        self.since = since
        self.timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self.url = url or self.URL
        self.parser = parser or GitHubTrendingParser()

    def get_source_name(self) -> str:
        return "github_trending"

    async def fetch_articles(self) -> list[Article]:
        logger.info("📰 Fetching GitHub Trending (%s)...", self.since)
        try:
            html = await self._download()
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.error("GitHub Trending fetch failed: %r", exc)
            return []

        records = self.parser.parse(html, limit=self.limit)
        if not records:
            logger.warning("GitHub Trending returned no repositories (markup changed?)")
        articles = self.transformer.transform_records(records, source=self.get_source_name())
        logger.info("✅ Fetched %d trending repositories", len(articles))
        return articles

    async def _download(self) -> str:
        async with self.rate_limiter:
            async with aiohttp.ClientSession(timeout=self.timeout, headers=self.HEADERS) as session:
                async with session.get(self.url, params={"since": self.since}) as response:
                    response.raise_for_status()
                    return await response.text()
