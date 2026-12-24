# AI Upskill Project — AI/ML News Agent Pipeline

**A multi-agent system that fetches tech news, keeps the AI/ML-relevant stories,
and writes a daily newsletter** — built milestone by milestone in Blend's AI
engineering upskill curriculum.

```
HN API · HN RSS · GitHub Trending ─► SQLite ─► NewsFilterAgent ─► SummarizerAgent ─► WriterAgent ─► newsletter.md
     (async, rate-limited)          (MCP)      (LLM + tools)     (+ SearchSkill/MCP)
```

## Features

- 🚀 **Async fetching** from Hacker News, RSS and GitHub Trending, concurrent and rate-limited (Strategy pattern)
- 🧱 **SOLID architecture**: `BaseFetcher` / `BaseAgent` templates, dependency injection, `FetcherFactory`
- 🤖 **LLM agents via LiteLLM** — provider-agnostic (this repo runs on OpenAI `gpt-4.1-nano`)
- 🔧 **Function calling**: safe AST calculator + (mock) web search
- 🔌 **MCP**: SQLite database server (`query_articles`, `search_articles`, `get_sources`) used by a reusable `SearchSkill`
- 📊 **Evaluation**: 30-case golden dataset, accuracy / precision / recall / F1, score MAE
- ✅ **~240 tests, 98 % coverage**; unit tests never call a real LLM

## Quick start

Requires Python 3.11+ and one LLM provider key.

```bash
git clone <your fork URL>
cd AIUpskillProject
python -m venv venv
venv\Scripts\activate            # Windows  (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # macOS/Linux: cp .env.example .env
```

Edit `.env`:

```dotenv
LITELLM_MODEL=openai/gpt-4.1-nano    # any LiteLLM model string
OPENAI_API_KEY=sk-...                # the key for that provider
```

Check the setup: `python scripts/verify_setup.py` and `python scripts/llm_smoke_test.py`.

## Usage

| Command | What it does |
|---------|--------------|
| `python -m src.complete_pipeline` | **Everything**: fetch → DB → filter → summarise → newsletter |
| `python -m src.complete_pipeline --skip-fetch --max-articles 15` | Re-run on the last fetch, capping LLM calls |
| `python -m src.main` | Fetch only → `data/articles/` |
| `python -m src.pipeline [--enhanced]` | Fetch + filter only (`--enhanced` = with tools) |
| `python -m src.evaluation.evaluator [--model M] [--threshold N]` | Score the filter on the golden dataset |
| `python scripts/mcp_hello_client.py` | MCP hello world |
| `python scripts/mcp_db_smoke_test.py` | Fill the DB and query it through MCP |

Outputs:

| Path | Content |
|------|---------|
| `data/articles/*.md` | Raw fetched articles (per source + `all_articles.md`) |
| `data/news_agent.db` | SQLite archive (read by the MCP server) |
| `data/context/filtered_articles.md` / `.json` | Kept articles + every judgment |
| `data/context/summary.md` | Topic summaries with links |
| `data/output/newsletter.md` | **The newsletter** |
| `data/evaluation/evaluation_report.md` | Evaluation metrics and misclassified cases |

## Evaluation

The filter agent is scored against `data/evaluation/golden_dataset.json`:
30 hand-labelled cases (16 relevant / 14 not) — the curriculum's 10, 10 real
titles fetched by this project (mostly title-only, like Hacker News), and 10
borderline cases and traps (AI regulation, AI hardware, "AI" as a buzzword,
"AI" = artificial insemination).

```bash
python -m src.evaluation.evaluator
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

## Tests

```bash
pytest                              # everything (live tests auto-skip without network/API key)
pytest -m "not llm"                 # no API cost
pytest -m llm -v                    # 4 tiny real LLM calls
pytest --cov=src --cov-report=term-missing
ruff check src tests && ruff format --check src tests
```

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — components, data flow, design principles
- [`docs/deployment.md`](docs/deployment.md) — configuration, scheduling, troubleshooting
- Design notes per milestone: [`design-decisions.md`](docs/design-decisions.md) (M2 SOLID),
  [`agent-design.md`](docs/agent-design.md) (M3), [`mcp-pipeline-design.md`](docs/mcp-pipeline-design.md) (M4)
- Original curriculum: [`docs/milestones/`](docs/milestones/), [`docs/curriculum/`](docs/curriculum/)

## Milestones

- ✅ M0 Setup · ✅ M1 Async fetcher · ✅ M2 SOLID refactoring · ✅ M3 First agent with tools ·
  ✅ M4 MCP multi-agent pipeline · ✅ M5 Evaluation & documentation

## Acknowledgments

Built on the [BLEND360/AIUpskillProject](https://github.com/BLEND360/AIUpskillProject) curriculum.
