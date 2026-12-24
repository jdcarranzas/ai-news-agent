"""Optional, narrow capabilities (Interface Segregation).

``BaseFetcher`` only holds what *every* source needs. Capabilities that only
some sources have live here as separate mix-in interfaces, so e.g. Hacker News
is never forced to implement an ``authenticate()`` it doesn't need.

Example::

    class PrivateApiFetcher(BaseFetcher, AuthenticatedFetcher):
        async def authenticate(self) -> bool: ...
        async def fetch_articles(self):
            if not await self.authenticate():
                return []
            ...
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.article import Article


class AuthenticatedFetcher(ABC):
    """For sources that require credentials before fetching."""

    @abstractmethod
    async def authenticate(self) -> bool:
        """Authenticate with the source; return ``True`` on success."""


class PaginatedFetcher(ABC):
    """For sources whose results are split across pages."""

    @abstractmethod
    async def fetch_page(self, page: int) -> list[Article]:
        """Fetch one page of results (1-indexed)."""
