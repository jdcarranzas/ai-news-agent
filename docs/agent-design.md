# Agent Design — Milestone 3

How the first AI agent is built, and where it deliberately differs from the
curriculum's sample code.

## Flow

```
data/articles/all_articles.md          (written by FetchOrchestrator, M1/M2)
        │  parse_articles_markdown()   src/parsers/article_markdown_parser.py
        ▼
NewsFilterAgent.execute()              Template Method (BaseAgent)
  1. _load_context  → parse + dedupe by URL (+ optional max_articles)
  2. _process       → judge every article concurrently (max_concurrent=5)
                       prompt → LiteLLM → extract_json_object → normalize_judgment
  3. _save_result   → data/context/filtered_articles.md   (consumed by M4)
                       data/context/filtered_articles.json (every judgment)
```

`python -m src.pipeline` runs fetch + filter; `--skip-fetch` re-filters the
last fetch, `--enhanced` uses the tool-calling agent, `--max-articles N` caps
LLM calls.

## Classes

| File | Responsibility |
|------|----------------|
| `src/agents/base_agent.py` | Template Method `execute()`, LiteLLM calls (sync + async), tool-calling loop, usage tracking |
| `src/agents/news_filter_agent.py` | Prompt, concurrency, threshold, markdown/JSON output |
| `src/agents/enhanced_filter_agent.py` | Same agent, but the prompt goes through the tool loop |
| `src/agents/response_parsing.py` | Find JSON in a free-form reply; validate/coerce it |
| `src/parsers/article_markdown_parser.py` | Read `MarkdownStorage` files back |
| `src/tools/calculator.py`, `web_search.py` | Tools + OpenAI-style schemas |
| `src/pipeline.py` | CLI: fetch → filter |

## Decisions

**Provider-agnostic.** The model always comes from `LITELLM_MODEL` (this repo
runs on `gpt-4.1-nano` via OpenAI). Nothing references a provider directly;
`drop_params=True` lets LiteLLM drop options a provider doesn't support.

**Sync *and* async LLM helpers.** Milestone 4's `SummarizerAgent` calls
`self._call_llm(prompt)` without `await`, and Milestone 5's evaluator calls
`agent._judge_relevance({...})` synchronously — both keep working. The filter
itself uses `_acall_llm` + `asyncio.gather` behind a semaphore, so ~50 articles
take seconds instead of minutes, without blocking the event loop.

**Deterministic, cheap classification.** `temperature=0`, one short JSON
answer per article, duplicates (the same HN story from the API and RSS) judged
once, and `num_retries=2` / `timeout=60s` on every call.

**Prompt engineering** (`SYSTEM_PROMPT`):
- explicit relevant / not-relevant topic lists;
- a scoring rubric with anchors (9-10, 6-8, 3-5, 1-2) so scores are comparable;
- `relevant` must agree with `score >= 6`;
- three few-shot examples, including a borderline "applied AI" case;
- the article is declared *data* and instructions inside it are to be ignored
  (prompt-injection guard — the input is scraped web content);
- "reply with ONLY one JSON object".

**Robust parsing.** `extract_json_object` handles plain JSON, ```json fences
and JSON wrapped in prose; `normalize_judgment` coerces `"yes"`/`"8.6"`/
comma-separated topics and clamps scores to 1-10. Anything unusable becomes a
"not relevant" judgment flagged `error=True`, so one bad reply never aborts a
run — and if *every* call fails, the run says to check the model/API key and
the CLI exits with code 1.

**Output format is a contract.** `filtered_articles.md` keeps the exact labels
M4's `SummarizerAgent` parses (`**Relevance Score:** N/10`, `**Reasoning:**`,
`**Key Topics:**`); every field is forced onto one line and `---` is replaced
so it can't break the section split. A test parses the output with M4's own
regexes.

**Tool calling.** `BaseAgent` implements the OpenAI-style loop LiteLLM
normalises: send `tools` → run each `tool_call` → append an assistant turn and
one `role="tool"` turn per call → repeat, capped at 10 rounds. Unknown tools,
malformed arguments and tool exceptions are returned *to the model* as
`{"success": false, "error": ...}` so it can recover. Async tool functions are
supported in the async loop (useful for M4's MCP-backed skills).

**Safe calculator.** The curriculum's `eval(expr, {"__builtins__": {}}, {})`
can be escaped (`().__class__.__base__.__subclasses__()`), and its input comes
from an LLM reading scraped text. The calculator parses the expression with
`ast` and only allows numbers, arithmetic operators, a few math functions and
an exponent cap. Tests include the escape attempts.

**`web_search` is a mock**, as in the curriculum, and says so in every result
(`"mock": true`, `[mock]` titles) so neither the model nor a reader mistakes
it for a real source.

## Testing strategy

- Unit tests never call a real LLM: an autouse fixture makes any un-mocked
  LiteLLM call fail the test, and `fake_llm` scripts replies (text, tool calls
  or exceptions) per call or per prompt.
- Covered: template order, messages/kwargs, error wrapping, sync/async tool
  loops, parallel tool calls, every tool error path, loop cap, filtering,
  threshold, dedupe, concurrency bound, M4 format compatibility, M5 sync API,
  pipeline CLI and exit codes.
- `tests/test_llm_live.py` (`@pytest.mark.llm`) runs 4 real, tiny calls against
  the model in `.env` (obvious AI vs. non-AI articles + a calculator tool call).
  Auto-skipped without `LITELLM_MODEL` + key; skip explicitly with
  `pytest -m "not llm"`.

## Known limitations

- `litellm==1.55.0` predates `gpt-4.1-*`; it recognises the model only via the
  price map it downloads at import time. Using `LITELLM_MODEL=openai/gpt-4.1-nano`
  makes the provider explicit and works offline too.
- LLM judgments are not perfectly stable across models/versions — Milestone 5
  adds a golden dataset to measure accuracy/precision/recall.
- `web_search` is mocked; a real search API would need its own key.
- LiteLLM caches its async HTTP client per process. Code that runs several
  separate event loops (e.g. `asyncio.run()` twice, or pytest's per-test loops)
  can hit `Event loop is closed` on the second loop — the live tests therefore
  share one loop per module (`loop_scope="module"`). The pipeline uses a
  single `asyncio.run()` and is not affected.
