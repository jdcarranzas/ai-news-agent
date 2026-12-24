# Deployment & Operations

The pipeline is a batch job: run it once a day and read
`data/output/newsletter.md`.

## Configuration (`.env`)

| Variable | Required | Example | Notes |
|----------|----------|---------|-------|
| `LITELLM_MODEL` | yes | `openai/gpt-4.1-nano` | any [LiteLLM model string](https://docs.litellm.ai/docs/providers) |
| `OPENAI_API_KEY` (or `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) | yes | `sk-...` | must match the provider of `LITELLM_MODEL` |
| `LOG_LEVEL` | no | `INFO` | `DEBUG` for more detail |
| `NEWS_AGENT_DB_PATH` | no | `data/news_agent.db` | SQLite archive location |
| `MCP_LOG_LEVEL` | no | `WARNING` | `INFO` logs every MCP tool call (on stderr) |

`.env` is git-ignored; never commit keys.

## Running

Always run from the repository root with the virtual environment's Python
(modules are run with `-m` so `src.` imports resolve):

```bash
venv\Scripts\activate
python -m src.complete_pipeline
```

Useful flags: `--skip-fetch` (reuse the last fetch), `--max-articles N` (cap
LLM calls), `--enhanced` (tool-using filter), `--db PATH`.

Exit code is `0` on success and `1` when the run can't produce a meaningful
result (no articles file, every LLM call failed) — schedulers can alert on it.

## Scheduling

**Windows — Task Scheduler**
1. *Create Basic Task* → trigger *Daily*, e.g. 08:45.
2. Action *Start a program*:
   - Program: `C:\path\to\AIUpskillProject\venv\Scripts\python.exe`
   - Arguments: `-m src.complete_pipeline`
   - Start in: `C:\path\to\AIUpskillProject`
3. To keep a log, use instead Program `cmd.exe` with arguments
   `/c venv\Scripts\python.exe -m src.complete_pipeline >> data\pipeline.log 2>&1`.

**macOS / Linux — cron**
```cron
45 8 * * * cd /path/to/AIUpskillProject && venv/bin/python -m src.complete_pipeline >> data/pipeline.log 2>&1
```

## Docker (optional)

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["python", "-m", "src.complete_pipeline"]
```

```bash
docker build -t ai-news-agent .
docker run --env-file .env -v "$(pwd)/data:/app/data" ai-news-agent
```

## Monitoring

- The CLI summary prints articles kept, topics, LLM calls and tokens.
- Inspect the archive: `sqlite3 data/news_agent.db "SELECT source, COUNT(*) FROM articles GROUP BY source;"`
- Every filter decision with its reasoning: `data/context/filtered_articles.json`.
- Re-run `python -m src.evaluation.evaluator` after changing the prompt, model or threshold.

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `Every filter judgment failed — check LITELLM_MODEL and your API key` | wrong/expired key, no credits, or model string unknown → try `openai/gpt-4.1-nano` |
| `LLM Provider NOT provided` | add the provider prefix to `LITELLM_MODEL` |
| `Event loop is closed` in your own scripts | call `asyncio.run()` once per process (LiteLLM caches its async client) |
| Newsletter has no "Related in archive" lists | MCP server didn't start: run `python scripts/mcp_hello_client.py`; check stderr lines prefixed `[db-mcp]` |
| A source returns 0 articles | it's logged as a warning; the others still run (check network / site markup) |
| HTTP errors behind a corporate proxy | aiohttp ignores `HTTPS_PROXY` by default (see Known limitations in `design-decisions.md`) |

## Data retention

Everything under `data/` except `data/evaluation/` is git-ignored and safe to
delete; the database dedupes by URL, so it grows only with new stories.
