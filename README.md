# AI News Agent

**A multi-agent system that fetches tech news, keeps the AI/ML-relevant stories,
and writes a daily newsletter.**

## What it is

```
HN API · HN RSS · GitHub Trending ─► SQLite ─► NewsFilterAgent ─► SummarizerAgent ─► WriterAgent ─► newsletter.md
     (async, rate-limited)          (MCP)      (LLM + tools)     (+ SearchSkill/MCP)
```

- 🚀 **Async fetching** from Hacker News, RSS and GitHub Trending, concurrent and rate-limited (Strategy pattern)
- 🧱 **SOLID architecture**: `BaseFetcher` / `BaseAgent` templates, dependency injection, `FetcherFactory`
- 🤖 **LLM agents via LiteLLM** — provider-agnostic (this repo runs on OpenAI `gpt-4.1-nano`)
- 🔧 **Function calling**: safe AST calculator + (mock) web search
- 🔌 **MCP**: SQLite database server (`query_articles`, `search_articles`, `get_sources`) used by a reusable `SearchSkill`
- 📊 **Evaluation**: 30-case golden dataset, accuracy / precision / recall / F1, score MAE
- ✅ **236 tests, 98 % line coverage**, none of them calls a real LLM or the network (8 more live tests are optional)

## Why

Tech feeds mix a few AI/ML stories with a lot of noise. This pipeline reads them once a day, keeps what matters to
an AI/ML engineer and explains each decision: every kept or dropped article has a score and a reason on disk.

It is also a study of how to trust an LLM step: the filter is measured against hand-labelled cases instead of being
judged by eye.

## How to run

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.12) and one LLM provider key.

```bash
git clone https://github.com/jdcarranzas/ai-news-agent
cd ai-news-agent
uv sync
cp .env.example .env
```

Edit `.env`:

```dotenv
LITELLM_MODEL=openai/gpt-4.1-nano    # any LiteLLM model string
OPENAI_API_KEY=sk-...                # the key for that provider
```

Check the setup: `uv run python scripts/verify_setup.py` and `uv run python scripts/llm_smoke_test.py` (both make one
small LLM call).

| Command | What it does |
|---------|--------------|
| `uv run python -m src.complete_pipeline` | **Everything**: fetch → DB → filter → summarise → newsletter |
| `uv run python -m src.complete_pipeline --skip-fetch --max-articles 15` | Re-run on the last fetch, capping LLM calls |
| `uv run python -m src.main` | Fetch only → `data/articles/` |
| `uv run python -m src.pipeline [--enhanced]` | Fetch + filter only (`--enhanced` = with tools) |
| `uv run python -m src.evaluation.evaluator [--model M] [--threshold N]` | Score the filter on the golden dataset |
| `uv run python scripts/mcp_hello_client.py` | MCP hello world |
| `uv run python scripts/mcp_db_smoke_test.py` | Fill the DB and query it through MCP |

Outputs:

| Path | Content |
|------|---------|
| `data/articles/*.md` | Raw fetched articles (per source + `all_articles.md`) |
| `data/news_agent.db` | SQLite archive (read by the MCP server) |
| `data/context/filtered_articles.md` / `.json` | Kept articles + every judgment |
| `data/context/summary.md` | Topic summaries with links |
| `data/output/newsletter.md` | **The newsletter** |
| `data/evaluation/evaluation_report.md` | Evaluation metrics and misclassified cases |

## How it's tested

```bash
just check                 # same gates as CI: hygiene, format, lint, types, test, regression
uv run pytest              # 236 tests: no network, no API cost
uv run pytest -m network   # 4 live tests against Hacker News and GitHub (skipped when offline)
uv run pytest -m llm       # 4 tiny real LLM calls (skipped without a model and key)
```

`just check` needs [just](https://just.systems/) and a running Docker (for gitleaks). Live tests are left out by default,
so CI never depends on another service.

`just regression` recomputes the metrics below from the recorded judgments and fails if the metrics code or the golden set
changed. It does not call the model, so it cannot tell whether a new prompt or model is worse: that needs a new evaluation.

### Evaluation

The filter agent is scored against `data/evaluation/golden_dataset.json`:
30 hand-labelled cases (16 relevant / 14 not) — 10 from the course, 10 real
titles fetched by this project (mostly title-only, like Hacker News), and 10
borderline cases and traps (AI regulation, AI hardware, "AI" as a buzzword,
"AI" = artificial insemination).

```bash
uv run python -m src.evaluation.evaluator
```

Latest run (`gpt-4.1-nano`, threshold 6): **accuracy 96.7 % (29/30), precision 100 %,
recall 93.8 %, F1 0.968** — the only miss is a title-only story about LLMs repeating
fake statistics. Details in [`data/evaluation/evaluation_report.md`](data/evaluation/evaluation_report.md)
(accuracy, precision, recall, F1, confusion matrix, accuracy by difficulty, and
every misclassified case with the model's reasoning).

## Project structure

```
src/
├── models/article.py            Article dataclass
├── fetchers/                    BaseFetcher + HackerNews, RSS, GitHub Trending (+ optional interfaces)
├── transformers/, parsers/      raw data → Article; markdown/HTML parsing
├── storage/                     ArticleStorage → Markdown, JSON
├── strategies/                  rate-limit strategies (Semaphore, TokenBucket)
├── factories/fetcher_factory.py config-driven fetcher creation
├── composition.py               the single place where concrete classes are wired
├── orchestrator.py, main.py     concurrent fetch of all sources
├── agents/                      BaseAgent, NewsFilterAgent (+Enhanced), SummarizerAgent, WriterAgent
├── tools/                       calculator, web_search (OpenAI-style tool schemas)
├── database/db_manager.py       SQLite archive
├── mcp_servers/                 database_server (3 tools), hello_server
├── skills/search_skill.py       MCP client wrapped as an agent skill
├── evaluation/                  golden-dataset evaluator + metrics
├── pipeline.py                  fetch → filter
└── complete_pipeline.py         fetch → DB → filter → summarise → write
tests/                           unit tests (LLM mocked) + opt-in live tests
docs/                            architecture, deployment, design decisions per milestone
```

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — components, data flow, design principles
- [`docs/deployment.md`](docs/deployment.md) — configuration, scheduling, troubleshooting
- Design notes: [`design-decisions.md`](docs/design-decisions.md) (SOLID refactor),
  [`agent-design.md`](docs/agent-design.md) (agents), [`mcp-pipeline-design.md`](docs/mcp-pipeline-design.md) (MCP)

## Project status

Working end to end: fetching, filtering, summarising, writing and evaluation. The web search tool is a mock.
Quality profile: **tool** ([ci-standard](https://github.com/jdcarranzas/ci-standard)).

## Acknowledgments

Built on the [BLEND360/AIUpskillProject](https://github.com/BLEND360/AIUpskillProject) curriculum, Blend's AI
engineering upskill program. The course material itself is not included here.
