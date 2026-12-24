"""Storage abstraction (Dependency Inversion)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from src.models.article import Article


class ArticleStorage(ABC):
    """Anything that can persist a list of articles.

    Fetchers and the orchestrator depend on this abstraction, never on a
    concrete storage, so implementations can be swapped freely.
    """

    @abstractmethod
    def save(self, articles: list[Article], filename: str | None = None) -> Path:
        """Persist ``articles`` and return where they were written."""
