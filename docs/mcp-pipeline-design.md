# MCP Pipeline Design — Milestone 4

## Flow

```
python -m src.complete_pipeline
 1. FetchOrchestrator (M1/M2) ─────────────► data/articles/all_articles.md
 2. DatabaseManager.insert_articles ───────► data/news_agent.db   (dedupe by URL)
 3. NewsFilterAgent (M3) ──────────────────► data/context/filtered_articles.md
      └─ relevance scores written back to the DB (update_relevance)
 4. SummarizerAgent ───────────────────────► data/context/summary.md
      └─ SearchSkill ──stdio──► database MCP server ──► SQLite
         ("related coverage already in our archive" per topic)
 5. WriterAgent ───────────────────────────► data/output/newsletter.md
```

Flags: `--skip-fetch`, `--max-articles N`, `--enhanced`, `--db PATH`.

## Components

| File | Role |
|------|------|
| `src/database/db_manager.py` | SQLite CRUD + search (stdlib `sqlite3` in worker threads) |
| `src/mcp_servers/database_server.py` | MCP server: `query_articles`, `search_articles`, `get_sources` |
| `src/mcp_servers/hello_server.py` | Evening 16 hello-world server (`greet`, `add`) |
| `src/skills/search_skill.py` | Skill: MCP client wrapped as `search()` / `recent()` |
| `src/agents/summarizer_agent.py` | Groups by topic, summarises, adds archive context |
| `src/agents/writer_agent.py` | Final newsletter |
| `src/complete_pipeline.py` | CLI wiring all five steps |

## Decisions (and fixes to the curriculum code)

**Never write to stdout in an MCP stdio server.** stdout *is* the JSON-RPC
channel; the curriculum's `print("🗄️ Database MCP Server starting...")` would
corrupt the first message. Servers log to stderr (quiet by default,
`MCP_LOG_LEVEL=INFO` to see each call).

**Match the pinned SDK (`mcp==1.1.2`).** It uses the low-level `Server` API and
`Tool(inputSchema=...)` — the curriculum's `input_schema=` does not exist in
this version. `FastMCP` only arrived in 1.2.

**How the server is launched.** `SearchSkill` starts
`sys.executable -m src.mcp_servers.database_server`:
- `sys.executable` = the caller's venv (a bare `python` may be another
  interpreter, especially on Windows);
- `-m` + `PYTHONPATH=<repo>` so `from src...` imports work (the curriculum's
  `python src/mcp/database_server.py` fails on them);
- the stdio client forwards only a handful of "safe" environment variables, so
  `NEWS_AGENT_DB_PATH`, `PYTHONPATH` and `PYTHONIOENCODING=utf-8` are passed
  explicitly (UTF-8 matters on Windows pipes);
- JSON payloads use `ensure_ascii=True`, so the stream is pure ASCII.

**One MCP session per agent run.** `SearchSkill` is an async context manager:
the summarizer opens one server process and runs all its searches through it.
`search()` outside a `with` still works (one-off session), as in the
curriculum.

**Skills never crash their agent.** Every `SearchSkill` call returns
`{"success": False, "error": ...}` on failure (server missing, timeout, tool
error), and `SummarizerAgent` treats archive context as optional — if MCP is
unavailable the newsletter is still produced. Server-side exceptions come back
as MCP `isError=True` results.

**Database.** Standard-library `sqlite3` via `asyncio.to_thread` instead of
`aiosqlite` (not a dependency in `pyproject.toml`). Inserts are batched in one
transaction with `INSERT OR IGNORE` (URL is `UNIQUE`); search uses SQL `LIKE`
with `%`/`_` escaped (the curriculum loads 1,000 rows into Python and filters
there); limits are clamped to 1-200. The filter agent's scores are written
back so `query_articles(min_relevance=6)` works through MCP.

**Grounded prompts.** Summarizer and writer are told to use only the given
facts, never invent numbers/links, and to treat article text as data. URLs are
kept through every stage (the curriculum's summarizer drops them, so its
newsletter can't link anything); the writer keeps the links verbatim and its
own `# ` title is stripped so the file has a single H1.

**Topic grouping.** First key topic, case-insensitive ("LLM" and "llm" merge);
at most `max_topics` (6) sections, the smallest groups merged into "Other".
Topic summaries run concurrently.

**Cheap edge cases.** No filtered articles → no summarizer/writer LLM calls, a
short "nothing today" newsletter instead. If *every* filter judgment fails,
the pipeline stops with a clear "check LITELLM_MODEL and your API key".

## Testing

- `DatabaseManager`: dedupe, filters, ordering, wildcard escaping, relevance
  updates, limit clamping (real SQLite in `tmp_path`).
- MCP server: in-memory transport (`create_connected_server_and_client_session`)
  for every tool and error path, **plus real stdio subprocess** runs of both
  servers.
- `SearchSkill`: real subprocess, session reuse, one-off mode, tool errors,
  unreachable server.
- Agents and pipeline: LLM mocked with `fake_llm`; the full pipeline test uses
  the real SQLite + MCP subprocess.

Code that runs inside the MCP subprocess is exercised by those stdio tests
but isn't counted by coverage (it runs in another process).

## Known limitations

- Keyword search is substring-based: "AI" also matches "ch**ai**n". SQLite FTS5
  (word-level, ranked) would be the next step.
- Windows: `mcp==1.1.2` has no Windows-specific process code; other users have
  reported stdio hangs on Windows with later versions. `SearchSkill` has a
  20 s timeout and the pipeline continues without archive context if it
  trips. Verify once with `python scripts/mcp_hello_client.py`.
- The summary groups by the LLM's free-text topic labels; synonyms
  ("LLM" / "Large Language Models") end up in separate groups.
