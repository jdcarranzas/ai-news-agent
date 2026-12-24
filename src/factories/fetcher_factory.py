"""Factory for creating fetchers from a type name + options."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from src.fetchers.base_fetcher import BaseFetcher
from src.fetchers.hackernews_fetcher import HackerNewsFetcher
from src.fetchers.rss_fetcher import RSSFetcher
from src.storage.base_storage import ArticleStorage
from src.transformers.article_transformer import ArticleTransformer


class FetcherFactory:
    """Creates fetchers by name (Factory pattern).

    New sources are added with ``register()`` — the factory itself never needs
    editing (Open/Closed). Source-specific options (``feed_url``, ``limit``,
    ``rate_limiter``...) are passed straight through as keyword arguments, so
    there are no per-source ``if`` branches in here.
    """

    _registry: dict[str, type[BaseFetcher]] = {
        "hackernews": HackerNewsFetcher,
        "rss": RSSFetcher,
    }

    @classmethod
    def create(
        cls,
        source_type: str,
        transformer: ArticleTransformer,
        storage: ArticleStorage,
        **kwargs: Any,
    ) -> BaseFetcher:
        """Build one fetcher. Raises ``ValueError`` for unknown types / bad options."""
        try:
            fetcher_class = cls._registry[source_type]
        except KeyError:
            available = ", ".join(cls.get_available_types())
            raise ValueError(
                f"Unknown fetcher type: {source_type!r} (available: {available})"
            ) from None

        try:
            return fetcher_class(transformer=transformer, storage=storage, **kwargs)
        except TypeError as exc:  # e.g. RSS without feed_url, or a typo in an option
            raise ValueError(f"Invalid options for {source_type!r}: {exc}") from exc

    @classmethod
    def create_many(
        cls,
        sources: Iterable[Mapping[str, Any]],
        transformer: ArticleTransformer,
        storage: ArticleStorage,
    ) -> list[BaseFetcher]:
        """Build fetchers from config dicts like ``{"type": "rss", "feed_url": ...}``."""
        fetchers = []
        for source in sources:
            options = dict(source)
            source_type = options.pop("type")
            fetchers.append(cls.create(source_type, transformer, storage, **options))
        return fetchers

    @classmethod
    def register(cls, name: str, fetcher_class: type[BaseFetcher]) -> None:
        """Add (or replace) a fetcher type."""
        if not (isinstance(fetcher_class, type) and issubclass(fetcher_class, BaseFetcher)):
            raise TypeError("fetcher_class must be a BaseFetcher subclass")
        cls._registry[name] = fetcher_class

    @classmethod
    def unregister(cls, name: str) -> None:
        cls._registry.pop(name, None)

    @classmethod
    def get_available_types(cls) -> list[str]:
        return sorted(cls._registry)
