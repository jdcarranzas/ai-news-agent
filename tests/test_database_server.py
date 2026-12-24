"""Tests for the database MCP server (in-memory transport + one real stdio run)."""

import json
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client
from mcp.shared.memory import create_connected_server_and_client_session

from src.database.db_manager import DatabaseManager
from src.mcp_servers.database_server import build_server
from src.skills.search_skill import REPO_ROOT, database_server_params


@pytest.fixture
async def db(tmp_path):
    manager = DatabaseManager(tmp_path / "mcp.db")
    await manager.initialize()
    await manager.insert_articles(
        [
            {
                "title": "New LLM agents",
                "url": "https://a",
                "source": "hackernews",
                "published_at": "2026-01-02",
                "relevance_score": 9,
            },
            {
                "title": "Rust 2.0",
                "url": "https://b",
                "source": "rss",
                "published_at": "2026-01-01",
            },
        ]
    )
    return manager


def _payload(result):
    assert result.isError is False, result.content[0].text
    return json.loads(result.content[0].text)


async def test_lists_three_tools(db):
    async with create_connected_server_and_client_session(build_server(db)) as session:
        tools = (await session.list_tools()).tools
    assert [t.name for t in tools] == ["query_articles", "search_articles", "get_sources"]
    assert all(t.inputSchema["type"] == "object" for t in tools)


async def test_tools_return_json(db):
    async with create_connected_server_and_client_session(build_server(db)) as session:
        query = _payload(await session.call_tool("query_articles", {"limit": 5}))
        relevant = _payload(await session.call_tool("query_articles", {"min_relevance": 6}))
        by_source = _payload(await session.call_tool("query_articles", {"source": "rss"}))
        search = _payload(await session.call_tool("search_articles", {"query": "llm"}))
        sources = _payload(await session.call_tool("get_sources", {}))

    assert [a["title"] for a in query["articles"]] == ["New LLM agents", "Rust 2.0"]
    assert relevant["total"] == 1 and by_source["articles"][0]["title"] == "Rust 2.0"
    assert search == {"query": "llm", "total": 1, "articles": search["articles"]}
    assert sources["sources"] == [
        {"source": "hackernews", "count": 1},
        {"source": "rss", "count": 1},
    ]


@pytest.mark.parametrize(
    "name, args, message",
    [
        ("search_articles", {"query": ""}, "must not be empty"),
        ("query_articles", {"limit": "lots"}, "limit must be an integer"),
        ("drop_tables", {}, "Unknown tool"),
    ],
)
async def test_errors_are_returned_as_tool_errors(db, name, args, message):
    async with create_connected_server_and_client_session(build_server(db)) as session:
        result = await session.call_tool(name, args)
    assert result.isError is True and message in result.content[0].text


async def test_real_stdio_subprocess(db):
    """End-to-end over stdio, exactly as SearchSkill launches it."""
    async with stdio_client(database_server_params(db.db_path)) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("search_articles", {"query": "rust"})
    assert _payload(result)["articles"][0]["title"] == "Rust 2.0"


async def test_hello_server_over_stdio():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "src.mcp_servers.hello_server"],
        env={
            **get_default_environment(),
            "PYTHONPATH": str(REPO_ROOT),
            "PYTHONIOENCODING": "utf-8",
        },
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        assert [t.name for t in (await session.list_tools()).tools] == ["greet", "add"]
        assert (await session.call_tool("greet", {"name": "Ana"})).content[
            0
        ].text == "Hello, Ana! 👋"
        assert (await session.call_tool("add", {"a": 2, "b": 3})).content[0].text == "2 + 3 = 5"
        assert (await session.call_tool("nope", {})).isError is True


def test_server_params_pass_environment(tmp_path):
    params = database_server_params(tmp_path / "x.db")
    assert params.command == sys.executable
    assert params.args == ["-m", "src.mcp_servers.database_server"]
    assert params.env["NEWS_AGENT_DB_PATH"] == str((tmp_path / "x.db").resolve())
    assert params.env["PYTHONPATH"] == str(REPO_ROOT)
