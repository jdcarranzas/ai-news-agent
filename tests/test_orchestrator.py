"""Tests for FetchOrchestrator (DIP: everything injected, mocks welcome)."""

import asyncio
import time
from datetime import datetime
from unittest.mock import AsyncMock, Mock

import pytest

from src import main as main_module
from src.fetchers.base_fetcher import BaseFetcher
from src.models.article import Article
from src.orchestrator import FetchOrchestrator
from src.storage.markdown_storage import MarkdownStorage


def _article(title: str, source: str = "test") -> Article:
    return Article(title, f"https://{source}.example/{title}", datetime(2026, 1, 1), source)


def _mock_fetcher(name: str, articles=None, delay: float = 0.0, error: Exception | None = None):
    fetcher = Mock(spec=BaseFetcher)
    fetcher.get_source_name.return_value = name

    async def fetch_and_save():
        await asyncio.sleep(delay)
        if error:
            raise error
        return articles or []

    fetcher.fetch_and_save = AsyncMock(side_effect=fetch_and_save)
    return fetcher


async def test_orchestrator_with_mocks():
    fetcher = _mock_fetcher("a", [_article("Test")])
    storage = Mock()

    articles = await FetchOrchestrator(fetchers=[fetcher], storage=storage).fetch_all()

    assert [a.title for a in articles] == ["Test"]
    fetcher.fetch_and_save.assert_awaited_once()
    storage.save.assert_called_once_with(articles, "all_articles.md")


async def test_combines_multiple_fetchers():
    fetchers = [
        _mock_fetcher("a", [_article("1"), _article("2")]),
        _mock_fetcher("b", [_article("3")]),
    ]
    articles = await FetchOrchestrator(fetchers=fetchers, storage=Mock()).fetch_all()
    assert [a.title for a in articles] == ["1", "2", "3"]


async def test_misbehaving_fetcher_does_not_break_others():
    fetchers = [
        _mock_fetcher("bad", error=RuntimeError("down")),
        _mock_fetcher("ok", [_article("ok")]),
    ]
    articles = await FetchOrchestrator(fetchers=fetchers, storage=Mock()).fetch_all()
    assert [a.title for a in articles] == ["ok"]


async def test_nothing_saved_when_no_articles():
    storage = Mock()
    assert (
        await FetchOrchestrator(fetchers=[_mock_fetcher("empty")], storage=storage).fetch_all()
        == []
    )
    storage.save.assert_not_called()


async def test_sources_run_concurrently():
    fetchers = [_mock_fetcher(str(i), [_article(str(i))], delay=0.3) for i in range(3)]
    start = time.perf_counter()
    await FetchOrchestrator(fetchers=fetchers, storage=Mock()).fetch_all()
    assert time.perf_counter() - start < 0.6  # sequential would be 0.9 s


def test_default_construction_keeps_working(monkeypatch, tmp_path):
    """Milestones 3-4 call FetchOrchestrator() with no arguments."""
    monkeypatch.chdir(tmp_path)
    orch = FetchOrchestrator()
    assert [f.get_source_name() for f in orch.fetchers][:2] == ["hackernews", "rss_hnrss.org"]
    assert isinstance(orch.storage, MarkdownStorage)

    storage = MarkdownStorage(tmp_path / "x")
    assert FetchOrchestrator(storage=storage).fetchers[0].storage is storage
    assert isinstance(FetchOrchestrator(fetchers=[]).storage, MarkdownStorage)


async def test_end_to_end_real_classes_against_fake_server(fake_server, transformer, storage):
    from src.composition import build_default_fetchers

    fetchers = build_default_fetchers(
        storage,
        transformer,
        sources=[
            {"type": "hackernews", "base_url": f"{fake_server}/v0"},
            {"type": "rss", "feed_url": f"{fake_server}/feed.xml"},
        ],
    )
    articles = await FetchOrchestrator(fetchers, storage).fetch_all()
    assert {a.source for a in articles} == {"hackernews", "rss"}
    assert len(articles) == 5
    assert sorted(p.name for p in storage.base_path.iterdir()) == [
        "all_articles.md",
        "hackernews_articles.md",
        f"rss_{fake_server.split('//')[1].replace(':', '_')}_articles.md",
    ]


# --------------------------------------------------------------- main
def _patch_orchestrator(monkeypatch, orchestrator):
    monkeypatch.setattr(main_module, "build_orchestrator", lambda: orchestrator)


async def test_main_success(monkeypatch, storage):
    _patch_orchestrator(
        monkeypatch, FetchOrchestrator([_mock_fetcher("a", [_article("a")])], storage)
    )
    assert await main_module.main() == 0


async def test_main_no_articles(monkeypatch, storage):
    _patch_orchestrator(monkeypatch, FetchOrchestrator([], storage))
    assert await main_module.main() == 1


async def test_main_unexpected_error(monkeypatch):
    def boom():
        raise RuntimeError("bad config")

    monkeypatch.setattr(main_module, "build_orchestrator", boom)
    assert await main_module.main() == 1


def test_build_orchestrator_wiring(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    orch = main_module.build_orchestrator()
    assert all(f.storage is orch.storage for f in orch.fetchers)
    assert len({id(f.transformer) for f in orch.fetchers}) == 1


def test_configure_logging(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "debug")
    main_module.configure_logging()


@pytest.mark.network
async def test_live_orchestrator(storage):
    from src.composition import build_default_fetchers

    articles = await FetchOrchestrator(build_default_fetchers(storage), storage).fetch_all()
    assert len({a.source for a in articles}) > 1
