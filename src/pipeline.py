"""Complete pipeline: fetch (M1/M2) -> filter with an AI agent (M3).

Run with:
    python -m src.pipeline                  # fetch + filter
    python -m src.pipeline --skip-fetch     # re-filter the last fetch (no HTTP)
    python -m src.pipeline --enhanced       # filter with tool use
    python -m src.pipeline --max-articles 10
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Any

from src.agents.enhanced_filter_agent import EnhancedFilterAgent
from src.agents.news_filter_agent import NewsFilterAgent
from src.main import build_orchestrator, configure_logging

logger = logging.getLogger("src.pipeline")

ARTICLES_PATH = Path("data/articles/all_articles.md")
FILTERED_PATH = Path("data/context/filtered_articles.md")


async def run_pipeline(
    *,
    fetch: bool = True,
    enhanced: bool = False,
    max_articles: int | None = None,
    articles_path: Path = ARTICLES_PATH,
    output_path: Path = FILTERED_PATH,
) -> dict[str, Any]:
    """Run fetch + filter and return the filter agent's result metadata."""
    if fetch:
        logger.info("📰 Step 1: fetching articles...")
        articles = await build_orchestrator().fetch_all()
        logger.info("✅ Fetched %d articles -> %s", len(articles), articles_path)
    if not articles_path.exists():
        raise FileNotFoundError(f"{articles_path} not found — run without --skip-fetch first")

    agent_cls = EnhancedFilterAgent if enhanced else NewsFilterAgent
    logger.info("🤖 Step 2: filtering with %s...", agent_cls.__name__)
    agent = agent_cls(max_articles=max_articles)
    return await agent.execute(str(articles_path), str(output_path))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch news and filter AI/ML articles.")
    parser.add_argument("--skip-fetch", action="store_true", help="reuse the last fetch")
    parser.add_argument("--enhanced", action="store_true", help="let the agent use tools")
    parser.add_argument("--max-articles", type=int, default=None, help="cap LLM calls")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = asyncio.run(
            run_pipeline(
                fetch=not args.skip_fetch, enhanced=args.enhanced, max_articles=args.max_articles
            )
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"❌ {exc}")
        return 1

    print("\n" + "=" * 60)
    print(f"🎉 Kept {result['total_output']}/{result['total_input']} articles")
    print(f"   Output: {result['output_path']}")
    usage = result["usage"]
    print(
        f"   LLM calls: {usage['llm_calls']} · tool calls: {usage['tool_calls']} · "
        f"tokens: {usage['prompt_tokens']} in / {usage['completion_tokens']} out"
    )
    if result["errors"]:
        print(f"   ⚠️  {result['errors']} articles could not be judged (see log)")
    print("=" * 60)
    return 0 if result["errors"] < max(result["total_input"], 1) else 1


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    configure_logging()
    sys.exit(main())
