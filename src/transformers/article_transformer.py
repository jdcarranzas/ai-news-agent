"""Transform raw data from any source into Article objects."""

from __future__ import annotations

import calendar
import html
import logging
import re
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
from typing import Any

from src.models.article import Article

logger = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<[^>]+>")
SUMMARY_MAX_CHARS = 200


class ArticleTransformer:
    """Converts raw source payloads into ``Article`` objects.

    Single Responsibility: data transformation only — no HTTP, no file I/O.

    ``transform_records`` is the generic, source-agnostic entry point: any new
    source that can produce plain dicts (``title``, ``url``, ``published_at``,
    ``summary``, ``score``) can reuse it without this class being modified
    (Open/Closed). The source-specific methods just map their payload shape
    onto that record format.
    """

    def transform_records(self, records: Iterable[Mapping[str, Any]], source: str) -> list[Article]:
        """Turn normalised dict records into Articles, skipping invalid ones."""
        articles: list[Article] = []
        for record in records:
            article = self._to_article(record, source)
            if article is not None:
                articles.append(article)
        return articles

    def transform_hackernews(self, items: Iterable[Mapping[str, Any] | None]) -> list[Article]:
        """Transform Hacker News API items (``None`` / link-less items are skipped)."""
        records = (
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "published_at": self._from_timestamp(item.get("time")),
                "summary": item.get("text") or "",
                "score": item.get("score") or 0,
            }
            for item in items
            if item
        )
        return self.transform_records(records, source="hackernews")

    def transform_rss(self, entries: Iterable[Any]) -> list[Article]:
        """Transform feedparser entries."""
        records = (
            {
                "title": entry.get("title"),
                "url": entry.get("link"),
                "published_at": self._from_struct_time(
                    entry.get("published_parsed") or entry.get("updated_parsed")
                ),
                "summary": entry.get("summary") or entry.get("description") or "",
            }
            for entry in entries
        )
        return self.transform_records(records, source="rss")

    # ------------------------------------------------------------------ helpers
    def _to_article(self, record: Mapping[str, Any], source: str) -> Article | None:
        title = (record.get("title") or "").strip()
        url = (record.get("url") or "").strip()
        if not title or not url:
            return None
        try:
            return Article(
                title=title,
                url=url,
                published_at=record.get("published_at") or datetime.now(tz=timezone.utc),
                source=source,
                summary=self.clean_summary(record.get("summary") or ""),
                score=int(record.get("score") or 0),
            )
        except (TypeError, ValueError) as exc:
            logger.warning("Skipping invalid %s record %r: %s", source, title, exc)
            return None

    @staticmethod
    def clean_summary(text: str, max_chars: int = SUMMARY_MAX_CHARS) -> str:
        """Strip HTML tags/entities and truncate."""
        return html.unescape(_TAG_RE.sub("", text)).strip()[:max_chars]

    @staticmethod
    def _from_timestamp(value: Any) -> datetime | None:
        if value is None:
            return None
        return datetime.fromtimestamp(value, tz=timezone.utc)

    @staticmethod
    def _from_struct_time(value: Any) -> datetime | None:
        if not value:
            return None
        return datetime.fromtimestamp(calendar.timegm(value), tz=timezone.utc)


if __name__ == "__main__":
    transformer = ArticleTransformer()
    raw_hn = [{"title": "Test", "url": "http://example.com", "time": 1234567890}]
    articles = transformer.transform_hackernews(raw_hn)
    assert len(articles) == 1 and articles[0].title == "Test"
    print("✅ Transformer works!")
