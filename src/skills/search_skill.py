"""SearchSkill — a reusable agent skill backed by the database MCP server."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

from src.database.db_manager import DB_PATH_ENV, default_db_path

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]


def database_server_params(db_path: str | Path | None = None) -> StdioServerParameters:
    """How to launch ``src.mcp_servers.database_server`` as a subprocess.

    * ``sys.executable`` — the same interpreter/venv as the caller (plain
      ``python`` may resolve to a different one, especially on Windows).
    * ``-m`` + ``PYTHONPATH`` — so ``from src...`` imports work from any cwd.
    * The MCP stdio client only forwards a few "safe" environment variables,
      so the database path must be passed explicitly.
    """
    env = {
        **get_default_environment(),
        "PYTHONPATH": str(REPO_ROOT),
        "PYTHONIOENCODING": "utf-8",
        "MCP_LOG_LEVEL": os.getenv("MCP_LOG_LEVEL", "WARNING"),
        DB_PATH_ENV: str(Path(db_path or default_db_path()).resolve()),
    }
    return StdioServerParameters(
        command=sys.executable, args=["-m", "src.mcp_servers.database_server"], env=env
    )


class SearchSkill:
    """High-level "find related articles" capability for agents.

    Agents ask for ``search("LLM")`` and get plain dicts back; they don't know
    about MCP sessions, subprocesses or JSON. Two ways to use it::

        async with SearchSkill() as skill:      # one server process, many calls
            await skill.search("LLM")
            await skill.search("agents")

        await SearchSkill().search("LLM")       # one-off (spawns a server per call)

    Failures never raise: they come back as ``{"success": False, "error": ...}``
    so a search problem can't break the agent using the skill.
    """

    def __init__(
        self,
        server_params: StdioServerParameters | None = None,
        *,
        db_path: str | Path | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        self.server_params = server_params or database_server_params(db_path)
        self.timeout_seconds = timeout_seconds
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None

    # ------------------------------------------------------------ lifecycle
    async def __aenter__(self) -> SearchSkill:
        stack = AsyncExitStack()
        try:
            read, write = await stack.enter_async_context(stdio_client(self.server_params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await asyncio.wait_for(session.initialize(), self.timeout_seconds)
        except BaseException:
            await stack.aclose()
            raise
        self._stack, self._session = stack, session
        return self

    async def __aexit__(self, *exc_info) -> None:
        stack, self._stack, self._session = self._stack, None, None
        if stack is not None:
            await stack.aclose()

    @property
    def connected(self) -> bool:
        return self._session is not None

    # ------------------------------------------------------------ skill API
    async def search(self, query: str, limit: int = 10) -> dict[str, Any]:
        """Keyword search; ``{"success", "query", "total", "articles"}``."""
        result = await self.call_tool("search_articles", {"query": query, "limit": limit})
        if not result["success"]:
            return {**result, "query": query, "total": 0, "articles": []}
        data = result["data"]
        logger.info("🔍 SearchSkill: %r -> %d matches", query, data["total"])
        return {
            "success": True,
            "query": query,
            "total": data["total"],
            "articles": data["articles"],
        }

    async def recent(self, limit: int = 10, min_relevance: int | None = None) -> dict[str, Any]:
        args: dict[str, Any] = {"limit": limit}
        if min_relevance is not None:
            args["min_relevance"] = min_relevance
        result = await self.call_tool("query_articles", args)
        if not result["success"]:
            return {**result, "articles": []}
        return {"success": True, **result["data"]}

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call any database tool; ``{"success": True, "data": {...}}`` or an error dict."""
        try:
            if self._session is None:
                async with SearchSkill(
                    self.server_params, timeout_seconds=self.timeout_seconds
                ) as s:
                    return await s.call_tool(name, arguments)
            result = await asyncio.wait_for(
                self._session.call_tool(name, arguments), self.timeout_seconds
            )
            # database_server only returns TextContent.
            text = result.content[0].text if result.content else ""  # type: ignore[union-attr]
            if result.isError:
                return {"success": False, "error": text or "tool error"}
            return {"success": True, "data": json.loads(text)}
        except Exception as exc:  # noqa: BLE001 - a skill must never crash its agent
            logger.warning("SearchSkill %s failed: %r", name, exc)
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"}


if __name__ == "__main__":
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")

    async def _demo() -> None:
        async with SearchSkill() as skill:
            result = await skill.search("AI", limit=5)
        print(f"success={result['success']} total={result.get('total')}")
        for article in result["articles"]:
            print(f"  - {article['title']}")

    asyncio.run(_demo())
