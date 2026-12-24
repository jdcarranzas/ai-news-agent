# Design Decisions — Milestone 2 Refactoring

## Summary

The Milestone 1 news fetcher was refactored to follow the five SOLID principles
and three design patterns (Factory, Strategy, Template Method). The refactor was
then validated by adding a third source, **GitHub Trending**, in a separate
commit (`bb65b99`) that adds new classes and touches **no existing class**.

## Architecture at a glance

```
                       src/composition.py  (composition root: the only place
                               │            that knows concrete classes)
                               ▼
  FetcherFactory ──creates──► BaseFetcher (ABC) ◄── HackerNewsFetcher
        ▲                       │  fetch_articles()      RSSFetcher
   register()                   │  get_source_name()     GitHubTrendingFetcher
                                │  fetch_and_save()  ← Template Method
              injected ┌────────┼─────────────┐
                       ▼        ▼             ▼
          ArticleTransformer  ArticleStorage  RateLimitStrategy (Strategy)
                              (ABC)           ├─ SemaphoreStrategy
                              ├─ MarkdownStorage ├─ TokenBucketStrategy
                              └─ JSONStorage     └─ NoRateLimit

  FetchOrchestrator(fetchers: list[BaseFetcher], storage: ArticleStorage)
```

## 1. Single Responsibility Principle

**Problem:** each M1 fetcher downloaded data, converted it into `Article`s and
owned its own storage.

**Solution**

| Class | One responsibility |
|-------|--------------------|
| `HackerNewsFetcher`, `RSSFetcher`, `GitHubTrendingFetcher` | Talk to one source over HTTP |
| `ArticleTransformer` | Raw payload → `Article` (cleaning HTML, dates, truncation) |
| `GitHubTrendingParser` | GitHub HTML → plain records |
| `MarkdownStorage` / `JSONStorage` | Persist articles |
| `FetchOrchestrator` | Run sources concurrently and merge results |
| `composition.py` | Wire concrete classes together |

**Benefit:** changing the summary length or the date handling touches only the
transformer; changing the output format touches only a storage class.

## 2. Open/Closed Principle

**Solution:** `BaseFetcher` (ABC) defines the contract; sources extend it.
`ArticleTransformer.transform_records()` is source-agnostic, so a new source
can reuse it without the transformer changing. `FetcherFactory.register()`
adds types without editing the factory.

**Proof — commit `bb65b99` (GitHub Trending):**

| File | Change |
|------|--------|
| `src/fetchers/github_trending_fetcher.py` | **new** |
| `src/parsers/github_trending_parser.py` | **new** |
| `src/composition.py` | +2 lines of wiring (`register("github", …)` + config entry) |
| `requirements.txt` | +`beautifulsoup4` |
| `hackernews_fetcher.py`, `rss_fetcher.py`, `base_fetcher.py`, `article_transformer.py`, storages, `fetcher_factory.py`, `orchestrator.py` | **untouched** ✅ |

The composition root is *meant* to change when the set of sources changes —
that is configuration, not modification of behaviour.

## 3. Liskov Substitution Principle

**Contract** (documented in `BaseFetcher`): `fetch_articles()` always returns a
`list[Article]` — empty on network/parse failures, never `None`, never an
exception for source problems. This was a real change from M1, where the HN
fetcher raised when the story list failed.

**Verification:** `tests/test_substitutability.py` runs the *same* tests against
every fetcher, for both a working and a broken source, plus a polymorphic
function typed against `BaseFetcher`. The orchestrator still keeps
`return_exceptions=True` as a safety net for third-party fetchers that break
the contract.

## 4. Interface Segregation Principle

`BaseFetcher` has exactly two abstract methods (`fetch_articles`,
`get_source_name`) and one template method (`fetch_and_save`) — enforced by
`tests/test_interfaces.py`. Capabilities only some sources need live in
`src/fetchers/interfaces.py` (`AuthenticatedFetcher`, `PaginatedFetcher`) and
are composed in as mix-ins (see the private-source example in the tests).

The orchestrator does **not** receive a transformer (the doc's example passes
one): it never transforms anything, so depending on it would be an unused
dependency.

## 5. Dependency Inversion Principle

- Fetchers receive `transformer`, `storage` and `rate_limiter` through the
  constructor and depend on `ArticleStorage` / `RateLimitStrategy`
  abstractions.
- `FetchOrchestrator` depends on `list[BaseFetcher]` + `ArticleStorage`.
- Concrete classes are chosen in one place: `src/composition.py` (used by
  `src/main.py`).
- `JSONStorage` exists to prove the swap works: the same fetchers write JSON
  instead of markdown with a one-line change.

**Compatibility decision:** Milestones 3 and 4 call `FetchOrchestrator()` with
no arguments. Both parameters are therefore optional and fall back to the
composition root's defaults. Explicit injection is still the primary path
(used by `main.py` and every test).

## Design patterns

### Factory — `src/factories/fetcher_factory.py`
`FetcherFactory.create("rss", transformer, storage, feed_url=…)` and
config-driven `create_many([{"type": "hackernews", "limit": 30}, …])`.
Source-specific options are forwarded as keyword arguments, so the factory has
**no per-source `if` branches** (the curriculum example special-cases RSS
inside `create`, which would force editing the factory for every new source
with options). Bad options surface as a clear `ValueError`.

### Strategy — `src/strategies/rate_limit_strategy.py`
`RateLimitStrategy` with `acquire()/release()` + `async with` support.

| Strategy | Used by default for | Why |
|----------|--------------------|-----|
| `SemaphoreStrategy(10)` | Hacker News | ~30 small concurrent JSON calls |
| `SemaphoreStrategy(5)` | RSS (base default) | one download per feed |
| `TokenBucketStrategy(10, 60)` | GitHub Trending | scraping a website: ≤ 10 req/min |
| `NoRateLimit` | tests / trusted sources | Null object |

`TokenBucketStrategy` uses `time.monotonic()` and an `asyncio.Lock`, so
concurrent callers cannot overdraw the bucket (the curriculum version is not
safe under `asyncio.gather`). It replaces `src/utils/rate_limiter.py` from M1.

### Template Method — `BaseFetcher.fetch_and_save()`
Fixed skeleton: `fetch_articles()` (varies) → save to
`<source>_articles.md` (shared).

## Other decisions

- **Async everywhere:** the orchestrator still uses `asyncio.gather` (the
  curriculum's DIP example loops sequentially, which would undo M1's speedup).
  A test asserts three 0.3 s sources finish in < 0.6 s.
- **Logging instead of `print`** in library code; `main.py` configures it from
  `LOG_LEVEL` in `.env`.
- **RSS source names** default to `rss_<host>` so several feeds don't
  overwrite each other's file.
- **GitHub parser** keeps only rows with a `/<owner>/<repo>/stargazers` link,
  skipping sponsor/ad blocks; stats come first in the summary so they survive
  the 200-character truncation. Verified against the live page (13/13 repos).
- **No `python-dateutil`:** feedparser already provides parsed UTC dates.

## Metrics

| | Before (M1) | After (M2) |
|-|-------------|------------|
| Sources | 2 | 3 |
| Production classes | 6 | 18 (incl. 5 abstract interfaces) |
| Abstract interfaces | 0 | 5 |
| Tests | 37 (+5 live) | 79 (+4 live) |
| Coverage | 89 % | 99 % |
| Files touched to add a source | fetcher + orchestrator | new files + 2 config lines |

## Trade-offs

- **More files/classes** — each is small and focused; navigation cost is
  higher for newcomers.
- **More constructor wiring** — mitigated by the factory and the composition
  root.
- **Optional defaults in `FetchOrchestrator`** — a small DIP compromise kept
  for compatibility with M3/M4.
- **Scraping GitHub is brittle** — isolated in `GitHubTrendingParser`, covered
  by an offline fixture, and a markup change degrades to `[]` + a warning
  instead of crashing the pipeline.

## Known limitations / next steps

- `aiohttp` ignores `HTTP(S)_PROXY` unless `trust_env=True`; behind a
  corporate proxy the fetchers would need that flag (a good candidate for an
  injected HTTP-session factory).
- The factory registry is class-level state; tests clean up after
  `register()`.
- M3 will plug `NewsFilterAgent` in after `FetchOrchestrator.fetch_all()`.

---

*Last updated: 2026-10-20 · By: Juan Carranza*
