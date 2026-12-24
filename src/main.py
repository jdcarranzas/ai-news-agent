"""Main entry point for the news fetcher.

Run with:  python -m src.main
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import warnings

from dotenv import load_dotenv

from src.composition import build_default_fetchers
from src.orchestrator import FetchOrchestrator
from src.storage.markdown_storage import MarkdownStorage
from src.transformers.article_transformer import ArticleTransformer

logger = logging.getLogger("src.main")


def configure_logging() -> None:
    load_dotenv()
    # litellm==1.55 triggers harmless pydantic serializer warnings on every response.
    warnings.filterwarnings("ignore", message="Pydantic serializer warnings", category=UserWarning)
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Third-party request logs ("LiteLLM completion()...", "HTTP Request: POST...")
    # drown out the pipeline's own messages; keep only their warnings and errors.
    for noisy in ("LiteLLM", "httpx", "httpx2", "httpcore", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def build_orchestrator() -> FetchOrchestrator:
    """Wire concrete implementations (dependency injection happens here)."""
    transformer = ArticleTransformer()
    storage = MarkdownStorage("data/articles")
    fetchers = build_default_fetchers(storage=storage, transformer=transformer)
    return FetchOrchestrator(fetchers=fetchers, storage=storage)


async def main() -> int:
    """Run the pipeline; return a process exit code."""
    print("=" * 60)
    print("  AI Agent Onboarding - News Fetcher")
    print("  Milestone 2: SOLID Refactoring")
    print("=" * 60)

    try:
        orchestrator = build_orchestrator()
        articles = await orchestrator.fetch_all()
    except Exception:  # noqa: BLE001 - top-level safety net
        logger.exception("❌ Unexpected error")
        return 1

    if not articles:
        print("\n❌ No articles fetched from any source (check your network).")
        return 1

    sources = sorted({a.source for a in articles})
    print("\n" + "=" * 60)
    print(f"✅ Success! Fetched {len(articles)} articles from: {', '.join(sources)}")
    # build_orchestrator() always injects a MarkdownStorage, which has base_path.
    print(f"📁 Saved to: {orchestrator.storage.base_path}")  # type: ignore[attr-defined]
    print("=" * 60)
    return 0


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    configure_logging()
    sys.exit(asyncio.run(main()))
