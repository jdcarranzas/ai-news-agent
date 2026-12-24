"""Tests for the SQLite DatabaseManager."""

from datetime import datetime

import pytest

from src.database.db_manager import DB_PATH_ENV, DatabaseManager, default_db_path
from src.models.article import Article


@pytest.fixture
async def db(tmp_path):
    manager = DatabaseManager(tmp_path / "sub" / "test.db")
    await manager.initialize()
    return manager


def _row(i, source="hackernews", **extra):
    return {
        "title": f"Article {i}",
        "url": f"https://x.example/{i}",
        "source": source,
        "published_at": f"2026-01-0{i}T00:00:00",
        **extra,
    }


async def test_initialize_creates_file_and_is_idempotent(db):
    assert db.db_path.exists()
    await db.initialize()
    assert await db.count() == 0


async def test_insert_skips_duplicate_urls(db):
    assert await db.insert_article(_row(1)) is True
    assert await db.insert_article(_row(1, source="rss")) is False
    assert await db.insert_articles([_row(1), _row(2), _row(3)]) == 2
    assert await db.count() == 3


async def test_insert_accepts_article_objects(db):
    article = Article("Obj", "https://obj.example", datetime(2026, 1, 1), "rss", "sum", 5)
    await db.insert_article(article)
    (row,) = await db.query_articles()
    assert row["title"] == "Obj" and row["score"] == 5
    assert row["published_at"] == "2026-01-01T00:00:00"


async def test_insert_requires_title_and_url(db):
    with pytest.raises(ValueError):
        await db.insert_article({"title": "", "url": "https://x"})


async def test_query_filters_and_orders(db):
    await db.insert_articles([_row(1), _row(2, source="rss"), _row(3)])
    assert [a["title"] for a in await db.query_articles()] == [
        "Article 3",
        "Article 2",
        "Article 1",
    ]
    assert [a["title"] for a in await db.query_articles(source="hackernews", limit=1)] == [
        "Article 3"
    ]


async def test_update_relevance_and_min_relevance(db):
    await db.insert_articles([_row(1), _row(2)])
    assert await db.update_relevance({"https://x.example/1": 9, "https://missing": 7}) == 1
    assert [a["title"] for a in await db.query_articles(min_relevance=6)] == ["Article 1"]


async def test_search_is_case_insensitive_and_escapes_wildcards(db):
    await db.insert_articles(
        [
            _row(1, title="New LLM agents"),
            _row(2, title="Rust release", summary="Faster llm inference in Rust"),
            _row(3, title="100% uptime", summary=""),
            _row(4, title="snake_case tips"),
        ]
    )
    assert {a["title"] for a in await db.search_articles("LLM")} == {
        "New LLM agents",
        "Rust release",
    }
    assert [a["title"] for a in await db.search_articles("%")] == ["100% uptime"]
    assert [a["title"] for a in await db.search_articles("_c")] == ["snake_case tips"]
    with pytest.raises(ValueError):
        await db.search_articles("  ")


async def test_search_ranks_by_relevance(db):
    await db.insert_articles([_row(1, title="AI one"), _row(2, title="AI two", relevance_score=9)])
    assert (await db.search_articles("AI"))[0]["title"] == "AI two"


async def test_get_sources(db):
    await db.insert_articles([_row(1), _row(2), _row(3, source="rss")])
    assert await db.get_sources() == [
        {"source": "hackernews", "count": 2},
        {"source": "rss", "count": 1},
    ]


@pytest.mark.parametrize("limit, expected", [(0, 1), (500, 3), ("2", 2)])
async def test_limit_is_clamped(db, limit, expected):
    await db.insert_articles([_row(1), _row(2), _row(3)])
    assert len(await db.query_articles(limit=limit)) == expected


async def test_bad_limit(db):
    with pytest.raises(ValueError):
        await db.query_articles(limit="many")


def test_default_path_from_env(monkeypatch, tmp_path):
    monkeypatch.delenv(DB_PATH_ENV, raising=False)
    assert default_db_path() == "data/news_agent.db"
    monkeypatch.setenv(DB_PATH_ENV, str(tmp_path / "env.db"))
    assert DatabaseManager().db_path == tmp_path / "env.db"
