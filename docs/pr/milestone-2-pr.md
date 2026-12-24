# Milestone 2: SOLID Refactoring

## Summary

Refactored the Milestone 1 fetcher to follow all five SOLID principles and three
design patterns, then proved extensibility by adding **GitHub Trending** without
modifying any existing class. Full reasoning in `docs/design-decisions.md`.

## Commits

1. `d85d8b1` — refactor: apply SOLID principles (no new sources)
2. `bb65b99` — **feat: GitHub Trending (OCP proof)**
3. docs: design decisions + PR description

## SOLID

- **SRP** — `ArticleTransformer` (transform), `GitHubTrendingParser` (HTML), storages (persist); fetchers only fetch.
- **OCP** — `BaseFetcher` ABC + generic `transform_records()` + `FetcherFactory.register()`.
- **LSP** — every fetcher returns `list[Article]` (empty on failure); one parametrised test suite runs against all fetchers, working and broken.
- **ISP** — `BaseFetcher` = 2 abstract methods + 1 template method; `AuthenticatedFetcher` / `PaginatedFetcher` are opt-in mix-ins.
- **DIP** — constructor injection everywhere; `ArticleStorage` with Markdown + JSON implementations; wiring lives only in `src/composition.py`.

## Design patterns

- **Factory** — `FetcherFactory.create()/create_many()/register()`, no per-source `if`s.
- **Strategy** — `SemaphoreStrategy`, `TokenBucketStrategy` (lock-protected), `NoRateLimit`.
- **Template Method** — `BaseFetcher.fetch_and_save()`.

## Proof of Open/Closed

Commit `bb65b99` adds `github_trending_fetcher.py` and `github_trending_parser.py`
and two lines of wiring in `src/composition.py`. **Not touched:**
`hackernews_fetcher.py`, `rss_fetcher.py`, `base_fetcher.py`,
`article_transformer.py`, `markdown_storage.py`, `fetcher_factory.py`,
`orchestrator.py`.

```bash
git show --stat bb65b99
```

## Testing

- **79 tests passing, 99 % coverage**, ruff clean; 4 live tests (`-m network`) auto-skip offline.
- New suites: `test_transformer`, `test_substitutability` (LSP), `test_interfaces` (ISP), `test_patterns` (Factory/Strategy/Template), `test_github_trending_fetcher`.
- Orchestrator tests use `Mock`/`AsyncMock` fetchers and storage — no HTTP, no disk.
- GitHub parser tested against an offline fixture and verified on the live page.

## Notable decisions

- Orchestrator stays **concurrent** (`asyncio.gather`).
- `FetchOrchestrator()` with no args still works (needed by M3/M4).
- New dependency: `beautifulsoup4==4.12.3`.
- `src/utils/rate_limiter.py` removed (replaced by the Strategy module).

## How to run

```bash
pip install -r requirements.txt
python -m src.main                 # HN + RSS + GitHub Trending -> data/articles/
pytest --cov=src --cov-report=term-missing
pytest -m network -v               # live APIs
```

## Review notes

No peer reviewers were available for this cohort checkpoint (logistics); merged
into my fork's `main` after self-review against the Checkpoint 2 criteria.
