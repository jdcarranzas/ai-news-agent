# Milestone 4: MCP-Powered Multi-Agent Pipeline

## Summary

Database MCP server + reusable `SearchSkill` + `SummarizerAgent` and `WriterAgent`,
wired into a 5-step pipeline that turns fetched news into a daily AI/ML newsletter.
Design notes in `docs/mcp-pipeline-design.md`.

```
fetch → SQLite → NewsFilterAgent → SummarizerAgent (+SearchSkill/MCP) → WriterAgent
```

## What I Built

**MCP**
- `src/mcp_servers/database_server.py` — tools `query_articles` (source / min_relevance / limit), `search_articles`, `get_sources`; logs to stderr; errors as `isError` results
- `src/mcp_servers/hello_server.py` + `scripts/mcp_hello_client.py` — Evening 16 hello world
- Built for the pinned `mcp==1.1.2` (`Tool(inputSchema=...)`, low-level `Server`)

**Database** — `src/database/db_manager.py` (stdlib `sqlite3`, no new dependency): batched inserts with URL dedupe, SQL `LIKE` search, relevance scores written back from the filter

**Skill** — `src/skills/search_skill.py`: MCP client as `search()` / `recent()`, one server process per agent run, never raises

**Agents**
- `SummarizerAgent` — groups by topic, concurrent grounded summaries, "related in archive" context via `SearchSkill`, keeps article links
- `WriterAgent` — grounded newsletter, links preserved, no LLM call on empty days

**Pipeline** — `python -m src.complete_pipeline [--skip-fetch] [--max-articles N] [--enhanced] [--db PATH]`

## Fixes vs. the curriculum sample code

- No `print()` to stdout in the stdio server (it corrupts the protocol)
- `inputSchema` instead of `input_schema` (mcp 1.1.2)
- Server launched with `sys.executable -m ...` + explicit env (imports, DB path, UTF-8 on Windows)
- `aiosqlite` (not in requirements) replaced by stdlib `sqlite3`
- URLs kept through summary → newsletter

## Testing

- **217 tests passing, 98 % coverage**, ruff clean (4 live LLM tests via `pytest -m llm`)
- MCP server tested in-memory **and** over a real stdio subprocess
- Full pipeline test: real SQLite + MCP subprocess, LLM mocked
- Smoke-tested against the real fetched data: 45 articles, 3 sources, search via MCP

## How to Run

```bash
python scripts/mcp_hello_client.py               # MCP basics
python -m src.main && python scripts/mcp_db_smoke_test.py
python -m src.complete_pipeline --max-articles 15
cat data/output/newsletter.md
```

## Next Steps

Milestone 5: golden dataset + accuracy/precision/recall/F1 for the filter agent.

## Review notes

No peer reviewers were available for this cohort checkpoint (logistics); self-reviewed
before merging into my fork's `main`.
