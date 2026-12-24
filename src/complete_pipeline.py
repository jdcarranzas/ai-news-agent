"""Complete multi-agent pipeline with MCP.

    fetch (M1/M2) -> SQLite -> NewsFilterAgent (M3) -> SummarizerAgent (+SearchSkill/MCP)
    -> WriterAgent -> data/output/newsletter.md

Run with:
    python -m src.complete_pipeline                     # everything
    python -m src.complete_pipeline --skip-fetch        # reuse data/articles/all_articles.md
    python -m src.complete_pipeline --max-articles 15   # cap filter LLM calls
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
from src.agents.summarizer_agent import SummarizerAgent
from src.agents.writer_agent import WriterAgent
from src.database.db_manager import DatabaseManager
from src.main import build_orchestrator, configure_logging
from src.parsers.article_markdown_parser import parse_articles_markdown
from src.skills.search_skill import SearchSkill

logger = logging.getLogger("src.complete_pipeline")

ARTICLES_PATH = Path("data/articles/all_articles.md")
FILTERED_PATH = Path("data/context/filtered_articles.md")
SUMMARY_PATH = Path("data/context/summary.md")
NEWSLETTER_PATH = Path("data/output/newsletter.md")


async def run_complete_pipeline(
    *,
    fetch: bool = True,
    enhanced: bool = False,
    max_articles: int | None = None,
    db_path: str | Path | None = None,
    articles_path: Path = ARTICLES_PATH,
    filtered_path: Path = FILTERED_PATH,
    summary_path: Path = SUMMARY_PATH,
    newsletter_path: Path = NEWSLETTER_PATH,
) -> dict[str, Any]:
    """Run all five steps; returns counts, output paths and LLM usage per agent."""
    report: dict[str, Any] = {"usage": {}}

    # 1. Fetch -------------------------------------------------------------
    if fetch:
        logger.info("📰 Step 1/5: fetching articles...")
        fetched = await build_orchestrator().fetch_all()
        report["fetched"] = len(fetched)
    if not articles_path.exists():
        raise FileNotFoundError(f"{articles_path} not found — run without --skip-fetch first")

    # 2. Store in SQLite (the MCP server's database) ----------------------------
    logger.info("💾 Step 2/5: saving articles to the database...")
    db = DatabaseManager(db_path)
    await db.initialize()
    articles = parse_articles_markdown(articles_path.read_text(encoding="utf-8"))
    report["new_in_db"] = await db.insert_articles(a for a in articles if a["url"])
    report["db_total"] = await db.count()
    logger.info("   %d new, %d total in %s", report["new_in_db"], report["db_total"], db.db_path)

    # 3. Filter ---------------------------------------------------------------
    logger.info("🤖 Step 3/5: filtering...")
    agent_cls = EnhancedFilterAgent if enhanced else NewsFilterAgent
    filter_agent = agent_cls(max_articles=max_articles)
    filtered = await filter_agent.execute(str(articles_path), str(filtered_path))
    report.update(judged=filtered["total_input"], kept=filtered["total_output"])
    report["filter_errors"] = filtered["errors"]
    report["usage"]["filter"] = filtered["usage"]
    if filtered["total_input"] and filtered["errors"] == filtered["total_input"]:
        raise RuntimeError("Every filter judgment failed — check LITELLM_MODEL and your API key")

    kept = parse_articles_markdown(filtered_path.read_text(encoding="utf-8"))
    await db.update_relevance({a["url"]: a["relevance_score"] for a in kept if a["url"]})

    # 4. Summarise (uses SearchSkill -> database MCP server) ----------------------
    logger.info("📝 Step 4/5: summarising...")
    summarizer = SummarizerAgent(search_skill=SearchSkill(db_path=db.db_path))
    summary = await summarizer.execute(str(filtered_path), str(summary_path))
    report["topics"] = summary["topics"]
    report["usage"]["summarizer"] = summary["usage"]

    # 5. Write ------------------------------------------------------------------
    logger.info("✍️  Step 5/5: writing newsletter...")
    written = await WriterAgent().execute(str(summary_path), str(newsletter_path))
    report["usage"]["writer"] = written["usage"]

    report["outputs"] = {
        "filtered": str(filtered_path),
        "summary": str(summary_path),
        "newsletter": str(newsletter_path),
    }
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fetch -> filter -> summarise -> write.")
    parser.add_argument("--skip-fetch", action="store_true", help="reuse the last fetch")
    parser.add_argument("--enhanced", action="store_true", help="filter with tool use")
    parser.add_argument("--max-articles", type=int, default=None, help="cap filter LLM calls")
    parser.add_argument("--db", default=None, help="SQLite path (default data/news_agent.db)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        report = asyncio.run(
            run_complete_pipeline(
                fetch=not args.skip_fetch,
                enhanced=args.enhanced,
                max_articles=args.max_articles,
                db_path=args.db,
            )
        )
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"\n❌ {exc}")
        return 1

    calls = sum(u["llm_calls"] for u in report["usage"].values())
    tokens_in = sum(u["prompt_tokens"] for u in report["usage"].values())
    tokens_out = sum(u["completion_tokens"] for u in report["usage"].values())
    print("\n" + "=" * 70)
    print("🎉 Complete pipeline finished")
    if "fetched" in report:
        print(f"   1. Fetched:     {report['fetched']} articles")
    print(f"   2. Database:    {report['new_in_db']} new / {report['db_total']} total")
    outputs = report["outputs"]
    print(f"   3. Filtered:    kept {report['kept']}/{report['judged']} -> {outputs['filtered']}")
    print(f"   4. Summarised:  {len(report['topics'])} topics -> {outputs['summary']}")
    print(f"   5. Newsletter:  {outputs['newsletter']}")
    print(f"   LLM calls: {calls} · tokens: {tokens_in} in / {tokens_out} out")
    if report["filter_errors"]:
        print(f"   ⚠️  {report['filter_errors']} articles could not be judged (see log)")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    configure_logging()
    sys.exit(main())
