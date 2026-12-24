"""Milestone 4 / Evening 16 — talk to the hello-world MCP server over stdio.

Run from the repo root:  python scripts/mcp_hello_client.py
"""

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import get_default_environment, stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,  # same venv as this script
        args=["-m", "src.mcp_servers.hello_server"],
        # Only a few env vars are forwarded by default; UTF-8 matters on Windows,
        # where a child's piped stdout otherwise uses the legacy code page.
        env={**get_default_environment(), "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"},
    )
    print("🔌 Connecting to hello-world server...")
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        print("\n📋 Available tools:")
        for tool in tools.tools:
            print(f"  - {tool.name}: {tool.description}")
        result = await session.call_tool("greet", {"name": "Alice"})
        print(f"\n🔧 greet -> {result.content[0].text}")
        result = await session.call_tool("add", {"a": 5, "b": 3})
        print(f"🔧 add   -> {result.content[0].text}")
    print("\n✅ MCP communication working!")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    asyncio.run(main())
