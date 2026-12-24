# Architecture

## Overview

A batch pipeline that turns public tech news into a short AI/ML newsletter.
Deterministic code does the I/O (fetching, storage, MCP); LLM agents do the
judgement (relevance, summaries, writing).

```
┌──────────────────────────────────────────────────────────────────────┐
│ Sources: Hacker News API · HN RSS · GitHub Trending (HTML)           │
└───────────────┬──────────────────────────────────────────────────────┘
                │ BaseFetcher subclasses, concurrent (asyncio.gather), rate-limited
                ▼
        FetchOrchestrator ──► data/articles/*.md          (MarkdownStorage)
                │
                ▼
        DatabaseManager  ──► data/news_agent.db ◄── database MCP server (stdio)
                │                                         ▲
                ▼                                         │ SearchSkill
        NewsFilterAgent  ──► data/context/filtered_articles.md (+ .json)
                │   (LLM judges each article concurrently; scores written back to DB)
                ▼                                         │
        SummarizerAgent ─────────────────────────────────┘
                │   (groups by topic, adds related archive articles, LLM summaries)
                ▼
        WriterAgent      ──► data/output/newsletter.md
```

Every hand-off between agents is a **markdown file** — human-readable,
diffable and easy to debug — and each agent can be run on its own.

## Design principles

**SOLID** (Milestone 2, details in `design-decisions.md`)
- *SRP* — fetchers fetch, transformers transform, storages store, agents judge/write.
- *OCP* — new sources extend `BaseFetcher` and are registered in
  `composition.py`; GitHub Trending was added without touching existing classes.
- *LSP* — every fetcher returns `list[Article]`, empty on failure; one
  parametrised test suite runs against all of them.
- *ISP* — `BaseFetcher` has two abstract methods; auth/pagination are opt-in interfaces.
- *DIP* — fetchers, orchestrator and agents receive their dependencies;
  concrete classes are chosen only in `composition.py` / the pipeline entry points.

**Patterns**
| Pattern | Where |
|---------|-------|
| Template Method | `BaseFetcher.fetch_and_save()`, `BaseAgent.execute()` (load → process → save) |
| Factory | `FetcherFactory.create()/create_many()/register()` |
| Strategy | `RateLimitStrategy` (Semaphore, TokenBucket, NoRateLimit) |
| Null Object | `NoRateLimit` |
| Skill / Adapter | `SearchSkill` hides MCP sessions behind `search()` |

**Async-first.** All network I/O is async: fetchers, LLM calls
(`litellm.acompletion`), the MCP client. Blocking work (`feedparser`, SQLite)
runs in worker threads. Synchronous LLM helpers exist only for callers that
need them.

**Fail soft, report loudly.** A failing source, a malformed LLM reply or an
unavailable MCP server degrades the result (fewer articles, no archive
context) instead of crashing the run; every failure is logged, counted and
surfaced in the CLI summary. The pipeline stops only when continuing is
pointless (every LLM call failed → bad key/model).

## Components

### Fetching (M1-M2)
`HackerNewsFetcher` (≤10 concurrent API calls), `RSSFetcher` (one download,
parsing in a thread), `GitHubTrendingFetcher` (HTML scraping with
BeautifulSoup, ≤10 requests/min token bucket). `ArticleTransformer` normalises
everything to `Article` (UTC dates, HTML stripped, 200-char summaries).

### Agents (M3-M4)
| Agent | Input → output | LLM calls |
|-------|----------------|-----------|
| `NewsFilterAgent` | all articles → kept articles + judgments | 1 per unique article, 5 concurrent, `temperature=0` |
| `EnhancedFilterAgent` | same, with calculator + web_search tools | tool loop, ≤10 rounds |
| `SummarizerAgent` | kept articles → topic summaries with links | 1 per topic (≤6), concurrent |
| `WriterAgent` | summary → newsletter | 1 (0 on empty days) |

Prompts declare the article text as *data* (prompt-injection guard), require
JSON/grounded output, and are covered by tests that inspect the exact
messages sent.

### MCP (M4)
`database_server` exposes `query_articles`, `search_articles`, `get_sources`
over stdio (logs on stderr — stdout is the protocol). `SearchSkill` launches it
with the caller's interpreter and an explicit environment, keeps one session
per agent run, and never raises into the agent.

### Evaluation (M5)
`FilterEvaluator` runs the agent's own `_ajudge_relevance` + `is_relevant` on
the golden dataset and reports accuracy, precision, recall, F1, score MAE,
a confusion matrix and accuracy by difficulty. `--model` and `--threshold`
make it easy to compare configurations.

## Technology choices

| Choice | Why |
|--------|-----|
| Python 3.11 + asyncio/aiohttp | concurrent I/O with little code |
| LiteLLM | one API for OpenAI/Anthropic/Gemini; model chosen in `.env` |
| `gpt-4.1-nano` | cheapest capable model: a full run costs well under one US cent |
| MCP | standard way to expose tools/data to agents, reusable by other clients |
| SQLite (stdlib) | zero setup, one file, no extra dependency |
| Markdown hand-offs | human-readable, git-friendly, debuggable |
| pytest + fakes | deterministic, free tests; live tests are opt-in |

## Performance and cost (typical run, ~50 unique articles)

- Fetch: a few seconds (all sources concurrently).
- Filter: ~50 small LLM calls, 5 in flight → seconds, not minutes.
- Summarise + write: ≤7 LLM calls.
- Tokens: a 10-article filter run measured ~5k in / ~0.4k out; a full run is
  roughly 30-40k tokens — fractions of a cent on `gpt-4.1-nano`.

## Known limitations

- Keyword search is substring-based (FTS5 would be the upgrade).
- Topic grouping relies on the LLM's free-text labels; synonyms create separate groups.
- `web_search` is a mock.
- Pinned `litellm==1.55.0` / `mcp==1.1.2` are old; `gpt-4.1-*` needs the
  `openai/` prefix to be recognised offline.
