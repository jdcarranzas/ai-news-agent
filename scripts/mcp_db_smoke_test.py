"""Milestone 4 / Evening 17-18 — populate the DB and query it through MCP.

Run from the repo root (after `python -m src.main` has fetched articles):
    python scripts/mcp_db_smoke_test.py
"""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.database.db_manager import DatabaseManager  # noqa: E402
from src.parsers.article_markdown_parser import parse_articles_markdown  # noqa: E402
from src.skills.search_skill import SearchSkill  # noqa: E402


async def main() -> None:
    db = DatabaseManager()
    await db.initialize()
    new = 0
    for md_file in sorted((ROOT / "data" / "articles").glob("*.md")):
        articles = parse_articles_markdown(md_file.read_text(encoding="utf-8"))
        new += await db.insert_articles(a for a in articles if a["url"])
    print(f"💾 {new} new articles, {await db.count()} total in {db.db_path}")

    async with SearchSkill(db_path=db.db_path) as skill:
        sources = await skill.call_tool("get_sources", {})
        print(f"\n🔧 get_sources -> {sources}")
        recent = await skill.recent(limit=3)
        print(f"\n🔧 query_articles(limit=3) -> {[a['title'] for a in recent['articles']]}")
        found = await skill.search("AI", limit=5)
        print(f"\n🔧 search_articles('AI') -> {found['total']} matches")
        for article in found["articles"]:
            print(f"   - {article['title']}")
    print("\n✅ Database MCP server working!")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
