"""Composition root: the ONE place where concrete classes are wired together.

Everything else depends on abstractions (``BaseFetcher``, ``ArticleStorage``,
``RateLimitStrategy``). Adding a new source means writing a new fetcher class,
registering it here and adding it to ``DEFAULT_SOURCES`` — no existing class
changes.
"""

from __future__ import annotations

from typing import Any

from src.factories.fetcher_factory import FetcherFactory
from src.fetchers.base_fetcher import BaseFetcher
from src.fetchers.github_trending_fetcher import GitHubTrendingFetcher
from src.storage.base_storage import ArticleStorage
from src.storage.markdown_storage import MarkdownStorage
from src.transformers.article_transformer import ArticleTransformer

# New sources plug in here — the factory and existing fetchers stay untouched.
FetcherFactory.register("github", GitHubTrendingFetcher)

DEFAULT_SOURCES: list[dict[str, Any]] = [
    {"type": "hackernews", "limit": 30},
    {"type": "rss", "feed_url": "https://hnrss.org/frontpage"},
    {"type": "github", "limit": 20},
]


def build_default_fetchers(
    storage: ArticleStorage | None = None,
    transformer: ArticleTransformer | None = None,
    sources: list[dict[str, Any]] | None = None,
) -> list[BaseFetcher]:
    """Create the standard set of fetchers sharing one storage + transformer."""
    return FetcherFactory.create_many(
        DEFAULT_SOURCES if sources is None else sources,
        transformer or ArticleTransformer(),
        storage or MarkdownStorage(),
    )
