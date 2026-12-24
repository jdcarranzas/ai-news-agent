"""Save articles to markdown files."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from src.models.article import Article
from src.storage.base_storage import ArticleStorage

logger = logging.getLogger(__name__)


class MarkdownStorage(ArticleStorage):
    """Markdown implementation of ``ArticleStorage``.

    Single Responsibility: file storage only (formatting of each article lives
    in ``Article.to_markdown``).
    """

    def __init__(self, base_path: str | Path = "data/articles") -> None:
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def save(self, articles: list[Article], filename: str | None = None) -> Path:
        if filename is None:
            filename = f"articles_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.md"

        filepath = self.base_path / filename
        parts = [
            "# News Articles\n\n",
            f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n",
            f"**Total Articles:** {len(articles)}\n\n",
            "---\n\n",
        ]
        for article in articles:
            parts.append(article.to_markdown())
            parts.append("\n---\n\n")

        filepath.write_text("".join(parts), encoding="utf-8")
        logger.info("💾 Saved %d articles to %s", len(articles), filepath)
        return filepath
