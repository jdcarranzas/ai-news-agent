# Milestone 3: First Agent with Tools

## Summary

Built `NewsFilterAgent`, an LLM agent (via LiteLLM, provider-agnostic — running on
`gpt-4.1-nano`) that keeps only AI/ML-relevant articles, plus a tool-using variant
with function calling, and a `fetch → filter` pipeline. Design notes in
`docs/agent-design.md`.

## What I Built

**BaseAgent** (`src/agents/base_agent.py`)
- Template Method `execute()`: load → process → save
- `_call_llm` / `_acall_llm` (sync + async), model from `LITELLM_MODEL`
- Tool-calling loop (`_call_llm_with_tools` / async), capped at 10 rounds; tool errors go back to the model
- Usage tracking (LLM calls, tool calls, tokens)

**NewsFilterAgent**
- Prompt with topic lists, scoring rubric, few-shot examples and a prompt-injection guard
- Concurrent judging (5 at a time), duplicate URLs judged once, `temperature=0`
- Robust JSON extraction + validation; failures become flagged "not relevant"
- Output `data/context/filtered_articles.md` (M4 format) + `.json` with all judgments

**Tools**
- `calculator` — AST-based, rejects code (the curriculum's `eval` sandbox is escapable)
- `web_search` — mock, clearly labelled
- `EnhancedFilterAgent` uses both via function calling

**Pipeline** — `python -m src.pipeline [--skip-fetch] [--enhanced] [--max-articles N]`

## Testing

- **171 unit tests passing, 99 % coverage**, ruff clean
- No real LLM calls in unit tests (autouse guard + `fake_llm` fixture)
- 4 live tests (`pytest -m llm`) against the configured model
- Compatibility tests for M4 (output parsed with SummarizerAgent's regexes) and M5 (sync `_judge_relevance`)

## Files

**Added:** `src/agents/{base_agent,news_filter_agent,enhanced_filter_agent,response_parsing}.py`,
`src/tools/{calculator,web_search}.py`, `src/parsers/article_markdown_parser.py`,
`src/pipeline.py`, `scripts/{llm_smoke_test,llm_examples}.py`, `docs/agent-design.md`,
tests: `test_base_agent`, `test_news_filter_agent`, `test_enhanced_filter_agent`,
`test_tools`, `test_response_parsing`, `test_article_markdown_parser`, `test_pipeline`, `test_llm_live`

**Modified:** `tests/conftest.py` (LLM fakes), `pyproject.toml` (`llm` marker), `.gitignore` (`data/context/`)

## How to Run

```bash
python scripts/llm_smoke_test.py         # LiteLLM reaches the model
python -m src.pipeline --max-articles 10 # fetch + filter (cheap first run)
cat data/context/filtered_articles.md
pytest -m "not llm" --cov=src            # unit tests, no API cost
pytest -m llm -v                         # live checks (a few cents at most)
```

## Next Steps

Milestone 4: MCP database server + Summarizer and Writer agents on top of `BaseAgent`.

## Review notes

No peer reviewers were available for this cohort checkpoint (logistics); self-reviewed
against the Checkpoint 3 criteria before merging into my fork's `main`.
