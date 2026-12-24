"""Hello World MCP server (Milestone 4 / Evening 16).

Run (it waits for a client on stdin):  python -m src.mcp_servers.hello_server
Try it with:                           python scripts/mcp_hello_client.py

IMPORTANT: on the stdio transport, stdout *is* the protocol channel — never
``print()`` in an MCP server; log to stderr instead.
"""

from __future__ import annotations

import asyncio

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

server = Server("hello-world")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="greet",
            description="Greet someone by name",
            inputSchema={
                "type": "object",
                "properties": {"name": {"type": "string", "description": "Who to greet"}},
                "required": ["name"],
            },
        ),
        Tool(
            name="add",
            description="Add two numbers",
            inputSchema={
                "type": "object",
                "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
                "required": ["a", "b"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    if name == "greet":
        return [TextContent(type="text", text=f"Hello, {arguments['name']}! 👋")]
    if name == "add":
        a, b = arguments["a"], arguments["b"]
        return [TextContent(type="text", text=f"{a} + {b} = {a + b}")]
    raise ValueError(f"Unknown tool: {name}")


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
