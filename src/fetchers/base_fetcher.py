"""Base fetcher contract (Open/Closed + Template Method)."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from src.models.article import Article
from src.storage.base_storage import ArticleStorage
from src.strategies.rate_limit_strategy import RateLimitStrategy, SemaphoreStrategy
from src.transformers.article_transformer import ArticleTransformer

logger = logging.getLogger(__name__)


class BaseFetcher(ABC):
    """Contract every news source must follow.

    Subclasses implement only what varies per source:

    * ``fetch_articles()`` — get the data and return ``list[Article]``.
      **Contract (LSP):** it must never return ``None`` and must not raise for
      source/network failures; log the problem and return ``[]`` instead.
    * ``get_source_name()`` — a short, filesystem-safe identifier.

    Dependencies are injected (Dependency Inversion): the fetcher never builds
    its own transformer, storage or rate limiter.
    """

    def __init__(
        self,
        transformer: ArticleTransformer,
        storage: ArticleStorage,
        rate_limiter: RateLimitStrategy | None = None,
    ) -> None:
        self.transformer = transformer
        self.storage = storage
        self.rate_limiter = rate_limiter or SemaphoreStrategy(max_concurrent=5)

    @abstractmethod
    async def fetch_articles(self) -> list[Article]:
        """Fetch articles from the source (``[]`` on failure, never ``None``)."""

    @abstractmethod
    def get_source_name(self) -> str:
        """Return the source identifier, e.g. ``'hackernews'``."""

    async def fetch_and_save(self) -> list[Article]:
        """Template method: fetch (varies per subclass) then save (same for all)."""
        articles = await self.fetch_articles()
        if articles:
            self.storage.save(articles, f"{self.get_source_name()}_articles.md")
        return articles

    def __repr__(self) -> str:
        return f"{type(self).__name__}(source={self.get_source_name()!r})"
