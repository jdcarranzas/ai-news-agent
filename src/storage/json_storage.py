"""Save articles as JSON — a second ArticleStorage to prove DIP swaps work."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from src.models.article import Article
from src.storage.base_storage import ArticleStorage

logger = logging.getLogger(__name__)


class JSONStorage(ArticleStorage):
    """Writes articles to ``<base_path>/<name>.json``.

    Markdown-style filenames (``x.md``) are accepted and re-suffixed to
    ``.json`` so callers don't need to know which storage they were given.
    """

    def __init__(self, base_path: str | Path = "data/articles_json") -> None:
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def save(self, articles: list[Article], filename: str | None = None) -> Path:
        if filename is None:
            filename = f"articles_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}"
        filepath = (self.base_path / filename).with_suffix(".json")

        payload = [{**asdict(a), "published_at": a.published_at.isoformat()} for a in articles]
        filepath.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("💾 Saved %d articles to %s", len(articles), filepath)
        return filepath
