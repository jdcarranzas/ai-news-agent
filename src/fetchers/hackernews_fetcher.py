"""Fetch top stories from the Hacker News API."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from src.fetchers.base_fetcher import BaseFetcher
from src.models.article import Article
from src.storage.base_storage import ArticleStorage
from src.strategies.rate_limit_strategy import RateLimitStrategy, SemaphoreStrategy
from src.transformers.article_transformer import ArticleTransformer

logger = logging.getLogger(__name__)


class HackerNewsFetcher(BaseFetcher):
    """Top stories from the HN Firebase API (https://github.com/HackerNews/API).

    Only knows how to *get* HN data; turning it into Articles is delegated to
    the injected transformer, and saving to the injected storage.
    """

    BASE_URL = "https://hacker-news.firebaseio.com/v0"

    def __init__(
        self,
        transformer: ArticleTransformer,
        storage: ArticleStorage,
        rate_limiter: RateLimitStrategy | None = None,
        *,
        limit: int = 30,
        timeout_seconds: float = 10.0,
        base_url: str | None = None,
    ) -> None:
        super().__init__(transformer, storage, rate_limiter or SemaphoreStrategy(10))
        self.limit = limit
        self.timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self.base_url = (base_url or self.BASE_URL).rstrip("/")

    def get_source_name(self) -> str:
        return "hackernews"

    async def fetch_articles(self) -> list[Article]:
        logger.info("📰 Fetching %d stories from HackerNews...", self.limit)
        try:
            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                story_ids = await self._get_json(session, f"{self.base_url}/topstories.json")
                items = await asyncio.gather(
                    *(self._fetch_item(session, sid) for sid in story_ids[: self.limit])
                )
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError) as exc:
            logger.error("HackerNews fetch failed: %r", exc)
            return []

        articles = self.transformer.transform_hackernews(items)
        logger.info("✅ Fetched %d HackerNews stories", len(articles))
        return articles

    async def _fetch_item(self, session: aiohttp.ClientSession, story_id: int) -> dict | None:
        """One story; failures are logged and become ``None`` (skipped later)."""
        try:
            return await self._get_json(session, f"{self.base_url}/item/{story_id}.json")
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as exc:
            logger.warning("Failed to fetch HN story %s: %r", story_id, exc)
            return None

    async def _get_json(self, session: aiohttp.ClientSession, url: str) -> Any:
        async with self.rate_limiter:
            async with session.get(url) as response:
                response.raise_for_status()
                return await response.json()
