"""Interface Segregation: BaseFetcher stays minimal, extras are opt-in."""

import inspect

import pytest

from src.fetchers.base_fetcher import BaseFetcher
from src.fetchers.hackernews_fetcher import HackerNewsFetcher
from src.fetchers.interfaces import AuthenticatedFetcher, PaginatedFetcher
from src.models.article import Article


def test_base_fetcher_only_requires_what_all_sources_need():
    assert BaseFetcher.__abstractmethods__ == {"fetch_articles", "get_source_name"}
    public = {n for n, _ in inspect.getmembers(BaseFetcher) if not n.startswith("_")}
    assert public == {"fetch_articles", "get_source_name", "fetch_and_save"}


def test_base_fetcher_cannot_be_instantiated(transformer, storage):
    with pytest.raises(TypeError):
        BaseFetcher(transformer, storage)


def test_existing_fetchers_are_not_forced_to_authenticate_or_paginate(transformer, storage):
    hn = HackerNewsFetcher(transformer, storage)
    assert not isinstance(hn, AuthenticatedFetcher)
    assert not isinstance(hn, PaginatedFetcher)


class _FakePrivateFetcher(BaseFetcher, AuthenticatedFetcher, PaginatedFetcher):
    """A source that needs *all* optional capabilities composes them in."""

    def __init__(self, transformer, storage, token):
        super().__init__(transformer, storage)
        self.token = token

    async def authenticate(self) -> bool:
        return self.token == "secret"

    async def fetch_page(self, page: int) -> list[Article]:
        return self.transformer.transform_records(
            [{"title": f"page {page}", "url": f"https://p.example/{page}"}], "private"
        )

    async def fetch_articles(self) -> list[Article]:
        if not await self.authenticate():
            return []
        return [a for page in (1, 2) for a in await self.fetch_page(page)]

    def get_source_name(self) -> str:
        return "private"


async def test_optional_interfaces_compose(transformer, storage):
    ok = _FakePrivateFetcher(transformer, storage, token="secret")
    assert [a.title for a in await ok.fetch_articles()] == ["page 1", "page 2"]

    denied = _FakePrivateFetcher(transformer, storage, token="wrong")
    assert await denied.fetch_articles() == []
