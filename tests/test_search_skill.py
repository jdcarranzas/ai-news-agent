"""Tests for SearchSkill (real MCP server subprocess over stdio)."""

import sys

import pytest
from mcp import StdioServerParameters

from src.database.db_manager import DatabaseManager
from src.skills.search_skill import SearchSkill


@pytest.fixture
async def db_path(tmp_path):
    db = DatabaseManager(tmp_path / "skill.db")
    await db.initialize()
    await db.insert_articles(
        [
            {
                "title": f"LLM story {i}",
                "url": f"https://l/{i}",
                "source": "hackernews",
                "published_at": f"2026-01-0{i}",
                "relevance_score": i,
            }
            for i in range(1, 4)
        ]
    )
    return db.db_path


async def test_session_reused_for_many_calls(db_path):
    async with SearchSkill(db_path=db_path) as skill:
        assert skill.connected
        first = await skill.search("llm", limit=2)
        second = await skill.search("nothing-matches")
        recent = await skill.recent(limit=5, min_relevance=2)
        sources = await skill.call_tool("get_sources", {})
    assert not skill.connected

    assert first["success"] and first["total"] == 2
    assert [a["title"] for a in first["articles"]] == ["LLM story 3", "LLM story 2"]
    assert second == {"success": True, "query": "nothing-matches", "total": 0, "articles": []}
    assert recent["total"] == 2
    assert sources["data"]["sources"] == [{"source": "hackernews", "count": 3}]


async def test_one_off_search_without_context_manager(db_path):
    result = await SearchSkill(db_path=db_path).search("story 1")
    assert result["success"] and result["articles"][0]["url"] == "https://l/1"


async def test_tool_errors_do_not_raise(db_path):
    async with SearchSkill(db_path=db_path) as skill:
        result = await skill.search("")
    assert result["success"] is False and "must not be empty" in result["error"]
    assert result["articles"] == []


async def test_unreachable_server_does_not_raise():
    broken = StdioServerParameters(command=sys.executable, args=["-c", "import sys; sys.exit(1)"])
    skill = SearchSkill(broken, timeout_seconds=5)
    result = await skill.search("anything")
    assert result["success"] is False and result["articles"] == []
    assert (await skill.recent())["success"] is False


async def test_entering_with_broken_server_raises_cleanly():
    broken = StdioServerParameters(command=sys.executable, args=["-c", "import sys; sys.exit(1)"])
    with pytest.raises(Exception):  # noqa: B017 - any transport error is acceptable
        async with SearchSkill(broken, timeout_seconds=5):
            pass
