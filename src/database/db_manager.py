"""SQLite database manager for articles.

Uses the standard-library ``sqlite3`` module and runs each operation in a
worker thread (``asyncio.to_thread``), so callers get an async API without an
extra dependency (the curriculum uses ``aiosqlite``, which isn't a
dependency of this project).
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from src.models.article import Article

logger = logging.getLogger(__name__)

DB_PATH_ENV = "NEWS_AGENT_DB_PATH"
DEFAULT_DB_PATH = "data/news_agent.db"
MAX_LIMIT = 200

_SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    url TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL,
    published_at TEXT NOT NULL,
    summary TEXT DEFAULT '',
    score INTEGER DEFAULT 0,
    relevance_score INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_source ON articles(source);
CREATE INDEX IF NOT EXISTS idx_published ON articles(published_at);
CREATE INDEX IF NOT EXISTS idx_relevance ON articles(relevance_score);
"""

_COLUMNS = "id, title, url, source, published_at, summary, score, relevance_score, created_at"


def default_db_path() -> str:
    """``$NEWS_AGENT_DB_PATH`` if set, else ``data/news_agent.db``."""
    return os.getenv(DB_PATH_ENV) or DEFAULT_DB_PATH


class DatabaseManager:
    """Async-friendly CRUD + search over the ``articles`` table."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path or default_db_path())
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ public API
    async def initialize(self) -> None:
        await asyncio.to_thread(self._run_script, _SCHEMA)
        logger.info("✅ Database initialized: %s", self.db_path)

    async def insert_article(self, article: Article | Mapping[str, Any]) -> bool:
        """Insert one article; ``False`` if its URL is already stored."""
        return await self.insert_articles([article]) == 1

    async def insert_articles(self, articles: Iterable[Article | Mapping[str, Any]]) -> int:
        """Insert many articles in one transaction; returns how many were new."""
        rows = [self._to_row(a) for a in articles]
        return await asyncio.to_thread(self._insert_many, rows)

    async def update_relevance(self, scores: Mapping[str, int]) -> int:
        """Set ``relevance_score`` by URL (from the filter agent); returns rows updated."""
        return await asyncio.to_thread(self._update_relevance, dict(scores))

    async def query_articles(
        self,
        source: str | None = None,
        limit: int = 50,
        min_relevance: int | None = None,
    ) -> list[dict[str, Any]]:
        """Newest articles first, optionally filtered by source / minimum relevance."""
        clauses, params = [], []
        if source:
            clauses.append("source = ?")
            params.append(source)
        if min_relevance is not None:
            clauses.append("relevance_score >= ?")
            params.append(int(min_relevance))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT {_COLUMNS} FROM articles{where} ORDER BY published_at DESC, id DESC LIMIT ?"
        return await asyncio.to_thread(self._fetch, sql, [*params, _clamp(limit)])

    async def search_articles(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        """Case-insensitive keyword search in title and summary (SQL ``LIKE``)."""
        query = (query or "").strip()
        if not query:
            raise ValueError("query must not be empty")
        pattern = "%" + query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql = (
            f"SELECT {_COLUMNS} FROM articles "
            "WHERE title LIKE ? ESCAPE '\\' OR summary LIKE ? ESCAPE '\\' "
            "ORDER BY relevance_score DESC, published_at DESC LIMIT ?"
        )
        return await asyncio.to_thread(self._fetch, sql, [pattern, pattern, _clamp(limit)])

    async def get_sources(self) -> list[dict[str, Any]]:
        """Distinct sources with their article counts."""
        sql = "SELECT source, COUNT(*) AS count FROM articles GROUP BY source ORDER BY count DESC"
        return await asyncio.to_thread(self._fetch, sql, [])

    async def count(self) -> int:
        rows = await asyncio.to_thread(self._fetch, "SELECT COUNT(*) AS n FROM articles", [])
        return rows[0]["n"]

    # ------------------------------------------------------------ sync internals
    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _run_script(self, script: str) -> None:
        with closing(self._connect()) as db, db:
            db.executescript(script)

    def _insert_many(self, rows: list[tuple]) -> int:
        with closing(self._connect()) as db, db:
            before = db.total_changes
            db.executemany(
                "INSERT OR IGNORE INTO articles "
                "(title, url, source, published_at, summary, score, relevance_score) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
            return db.total_changes - before

    def _update_relevance(self, scores: dict[str, int]) -> int:
        with closing(self._connect()) as db, db:
            before = db.total_changes
            db.executemany(
                "UPDATE articles SET relevance_score = ? WHERE url = ?",
                [(int(score), url) for url, score in scores.items()],
            )
            return db.total_changes - before

    def _fetch(self, sql: str, params: list[Any]) -> list[dict[str, Any]]:
        with closing(self._connect()) as db:
            return [dict(row) for row in db.execute(sql, params).fetchall()]

    @staticmethod
    def _to_row(article: Article | Mapping[str, Any]) -> tuple:
        data = article.__dict__ if isinstance(article, Article) else dict(article)
        published = data.get("published_at") or datetime.now()
        if isinstance(published, datetime):
            published = published.isoformat()
        if not data.get("title") or not data.get("url"):
            raise ValueError("article needs a title and a url")
        return (
            data["title"],
            data["url"],
            data.get("source") or "unknown",
            str(published),
            data.get("summary") or "",
            int(data.get("score") or 0),
            int(data.get("relevance_score") or 0),
        )


def _clamp(limit: Any) -> int:
    try:
        return max(1, min(int(limit), MAX_LIMIT))
    except (TypeError, ValueError):
        raise ValueError(f"limit must be an integer, got {limit!r}") from None


if __name__ == "__main__":

    async def _demo() -> None:
        db = DatabaseManager()
        await db.initialize()
        await db.insert_article(
            {"title": "Test Article", "url": "https://test.com/article1", "source": "test"}
        )
        for article in await db.query_articles(limit=10):
            print(f"  - {article['title']}")

    asyncio.run(_demo())
