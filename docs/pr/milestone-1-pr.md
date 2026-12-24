# Milestone 1: Async News Fetcher

## Summary

Async news fetcher that pulls from Hacker News (API) and RSS concurrently,
rate-limits outgoing requests, and saves everything to markdown.

## What I Built

**2 fetchers**
- `HackerNewsFetcher` — top stories via the HN Firebase API; one shared
  `aiohttp.ClientSession`, per-request timeout, skips Ask HN / deleted / failing items.
- `RSSFetcher` — downloads the feed with aiohttp (non-blocking) and parses it with
  `feedparser` in a worker thread (`asyncio.to_thread`); strips HTML from summaries,
  uses feedparser's parsed UTC dates (no extra dependency).

**Infrastructure**
- `Article` dataclass with validation + `to_markdown()`
- `MarkdownStorage` (UTF-8, auto-generated timestamped filenames)
- `RateLimiter` — semaphore based, 10 concurrent requests max for HN
- `FetchOrchestrator` — runs every source with `asyncio.gather(..., return_exceptions=True)`,
  so one failing source never takes the others down
- `src/main.py` entry point (exit code 1 if nothing could be fetched)

## Design notes

- Dependencies (storage, base URL, concurrency, timeout, list of jobs) are injectable,
  which keeps tests offline and fast and prepares the ground for Milestone 2 (SOLID).
- Dates are timezone-aware UTC across both sources.

## Testing

- **37 unit tests passing, 89% coverage** (target 60%).
- Unit tests run against a local aiohttp server that imitates the HN API and an RSS
  feed: no internet needed, ~3 s total.
- Tests prove concurrency (6 × 0.2 s items finish in < 0.8 s) and that the rate
  limiter really throttles (1 slot ⇒ ≥ 1.0 s).
- 5 live tests (`@pytest.mark.network`) hit the real APIs; they are skipped
  automatically when offline.
- `ruff check` and `ruff format` clean.

## Files

| Area | Files |
|------|-------|
| Models | `src/models/article.py` |
| Fetchers | `src/fetchers/hackernews_fetcher.py`, `src/fetchers/rss_fetcher.py` |
| Storage | `src/storage/markdown_storage.py` |
| Utils | `src/utils/rate_limiter.py` |
| Orchestration | `src/orchestrator.py`, `src/main.py` |
| Tests | `tests/conftest.py`, `tests/test_article.py`, `tests/test_storage.py`, `tests/test_rate_limiter.py`, `tests/test_hackernews_fetcher.py`, `tests/test_rss_fetcher.py`, `tests/test_orchestrator.py` |
| Practice | `scripts/practice_async.py`, `scripts/hackernews_workflow.py` |
| Config | `pyproject.toml` (pytest, coverage, ruff), `.gitignore` (`data/articles/`) |

## How to Run

```bash
python -m src.main                       # fetch everything -> data/articles/all_articles.md
pytest --cov=src --cov-report=term-missing
pytest -m network -v                     # live API tests only
ruff check src tests && ruff format --check src tests
```

## Next Steps

Milestone 2: SOLID refactoring — extract a common fetcher interface and add
GitHub Trending without editing existing fetchers.
