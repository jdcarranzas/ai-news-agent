"""Database MCP server — exposes the article database as MCP tools.

Tools: ``query_articles``, ``search_articles``, ``get_sources``.

Run:  python -m src.mcp_servers.database_server
The database path comes from ``$NEWS_AGENT_DB_PATH`` (default
``data/news_agent.db``). Clients normally don't start it by hand:
``SearchSkill`` spawns it over stdio.

Logs go to **stderr**: stdout carries the JSON-RPC protocol, so a single
``print()`` there would corrupt the connection.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from src.database.db_manager import MAX_LIMIT, DatabaseManager

logger = logging.getLogger(__name__)

SERVER_NAME = "news-database"

TOOLS = [
    Tool(
        name="query_articles",
        description=(
            "List stored news articles, newest first. Optionally filter by source "
            "and/or a minimum AI-relevance score (0-10, set by the filter agent)."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "source": {
                    "type": "string",
                    "description": "Exact source name, e.g. 'hackernews', 'rss', 'github_trending'",
                },
                "min_relevance": {"type": "integer", "minimum": 0, "maximum": 10},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT, "default": 20},
            },
        },
    ),
    Tool(
        name="search_articles",
        description="Keyword search (case-insensitive) in article titles and summaries.",
        inputSchema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keyword or phrase"},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT, "default": 10},
            },
            "required": ["query"],
        },
    ),
    Tool(
        name="get_sources",
        description="List the sources in the database with their article counts.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


def build_server(db: DatabaseManager) -> Server:
    """Create the MCP server bound to ``db`` (separate from ``main`` so tests can use it)."""
    server = Server(SERVER_NAME)

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        return TOOLS

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        # Exceptions raised here are returned to the client as isError=True results.
        logger.info("tool %s(%s)", name, arguments)
        if name == "query_articles":
            articles = await db.query_articles(
                source=arguments.get("source"),
                limit=arguments.get("limit", 20),
                min_relevance=arguments.get("min_relevance"),
            )
            payload = {"total": len(articles), "articles": articles}
        elif name == "search_articles":
            query = arguments.get("query", "")
            articles = await db.search_articles(query, limit=arguments.get("limit", 10))
            payload = {"query": query, "total": len(articles), "articles": articles}
        elif name == "get_sources":
            sources = await db.get_sources()
            payload = {"total": len(sources), "sources": sources}
        else:
            raise ValueError(f"Unknown tool: {name}")
        # ensure_ascii keeps the stream pure ASCII, immune to console encodings (Windows).
        return [TextContent(type="text", text=json.dumps(payload))]

    return server


async def main() -> None:
    # Quiet by default (its stderr is shown inside the client's output);
    # run with MCP_LOG_LEVEL=INFO to see every tool call.
    logging.basicConfig(
        level=os.getenv("MCP_LOG_LEVEL", "WARNING").upper(),
        stream=sys.stderr,
        format="[db-mcp] %(levelname)s %(message)s",
    )
    db = DatabaseManager()
    await db.initialize()
    server = build_server(db)
    logger.info("Database MCP server ready (%s)", db.db_path)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
