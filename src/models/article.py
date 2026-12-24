"""Article data model."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass
class Article:
    """A single news article coming from any source.

    Using a dataclass gives us ``__init__``, ``__repr__`` and ``__eq__`` for free.
    """

    title: str
    url: str
    published_at: datetime
    source: str
    summary: str = ""
    score: int = 0

    def __post_init__(self) -> None:
        """Validate required fields after initialization."""
        if not self.title or not self.title.strip():
            raise ValueError("Article must have a title")
        if not self.url or not self.url.strip():
            raise ValueError("Article must have a URL")

    def to_markdown(self) -> str:
        """Render the article as a markdown section."""
        return (
            f"## {self.title}\n\n"
            f"**Source:** {self.source}  \n"
            f"**URL:** {self.url}  \n"
            f"**Published:** {self.published_at.strftime('%Y-%m-%d %H:%M')}  \n"
            f"**Score:** {self.score}\n\n"
            f"{self.summary}\n"
        )


if __name__ == "__main__":
    article = Article(
        title="Test Article",
        url="https://example.com",
        published_at=datetime.now(),
        source="test",
    )
    print(article.to_markdown())
    print("✅ Article model works!")
