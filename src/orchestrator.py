"""Run many fetchers concurrently and merge their results."""

from __future__ import annotations

import asyncio
import logging

from src.fetchers.base_fetcher import BaseFetcher
from src.models.article import Article
from src.storage.base_storage import ArticleStorage

logger = logging.getLogger(__name__)


class FetchOrchestrator:
    """Coordinates fetchers (Dependency Inversion).

    Depends only on abstractions: a list of ``BaseFetcher`` and an
    ``ArticleStorage``. Both are injected; if omitted, the defaults from the
    composition root are used so ``FetchOrchestrator()`` keeps working for
    Milestones 3-4.
    """

    OUTPUT_FILENAME = "all_articles.md"

    def __init__(
        self,
        fetchers: list[BaseFetcher] | None = None,
        storage: ArticleStorage | None = None,
    ) -> None:
        if fetchers is None or storage is None:
            from src.composition import build_default_fetchers
            from src.storage.markdown_storage import MarkdownStorage

            storage = storage or MarkdownStorage()
            fetchers = build_default_fetchers(storage) if fetchers is None else fetchers
        self.fetchers = fetchers
        self.storage = storage

    async def fetch_all(self) -> list[Article]:
        """Fetch + save every source concurrently; save the combined list too.

        A source that misbehaves (raises despite the BaseFetcher contract) is
        logged and skipped — it never takes the others down.
        """
        logger.info("🚀 Fetching from %d sources...", len(self.fetchers))
        results = await asyncio.gather(
            *(fetcher.fetch_and_save() for fetcher in self.fetchers),
            return_exceptions=True,
        )

        all_articles: list[Article] = []
        for fetcher, result in zip(self.fetchers, results, strict=True):
            name = fetcher.get_source_name()
            if isinstance(result, BaseException):
                logger.error("⚠️  %s failed: %r", name, result)
                continue
            logger.info("✅ %s: %d articles", name, len(result))
            all_articles.extend(result)

        if all_articles:
            self.storage.save(all_articles, self.OUTPUT_FILENAME)

        logger.info("🎉 Total: %d articles from %d sources", len(all_articles), len(self.fetchers))
        return all_articles
