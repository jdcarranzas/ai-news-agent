"""Tests for the complete multi-agent pipeline (LLM mocked, real SQLite + MCP)."""

import json
from datetime import datetime

import pytest

from src import complete_pipeline
from src.database.db_manager import DatabaseManager
from src.models.article import Article
from src.storage.markdown_storage import MarkdownStorage


def _llm(kwargs):
    system = kwargs["messages"][0]["content"]
    prompt = kwargs["messages"][-1]["content"]
    if "news analyst" in system:  # NewsFilterAgent
        relevant = "GPT" in prompt
        return json.dumps(
            {
                "relevant": relevant,
                "relevance_score": 9 if relevant else 1,
                "reasoning": "LLM news" if relevant else "not AI",
                "key_topics": ["LLM"] if relevant else [],
            }
        )
    if "summary section" in system:  # SummarizerAgent
        return "LLMs had a big day."
    return "Hello readers!\n\n## 🤖 LLM\nLLMs had a big day."  # WriterAgent


@pytest.fixture
def paths(tmp_path):
    storage = MarkdownStorage(tmp_path / "articles")
    articles = storage.save(
        [
            Article("GPT-6 announced", "https://n/gpt6", datetime(2026, 1, 1), "hackernews"),
            Article("Rust 2.0", "https://n/rust", datetime(2026, 1, 1), "rss"),
        ],
        "all_articles.md",
    )
    return {
        "articles_path": articles,
        "filtered_path": tmp_path / "context" / "filtered.md",
        "summary_path": tmp_path / "context" / "summary.md",
        "newsletter_path": tmp_path / "output" / "newsletter.md",
        "db_path": tmp_path / "news.db",
    }


async def test_full_run_without_fetch(fake_llm, paths):
    fake_llm(_llm)
    report = await complete_pipeline.run_complete_pipeline(fetch=False, **paths)

    assert report["new_in_db"] == 2 and report["db_total"] == 2
    assert report["judged"] == 2 and report["kept"] == 1
    assert report["topics"] == ["LLM"]
    assert set(report["usage"]) == {"filter", "summarizer", "writer"}
    assert "LLMs had a big day." in paths["newsletter_path"].read_text(encoding="utf-8")

    # relevance written back to the DB the MCP server reads
    relevant = await DatabaseManager(paths["db_path"]).query_articles(min_relevance=6)
    assert [a["title"] for a in relevant] == ["GPT-6 announced"]

    # second run: nothing new in the DB
    again = await complete_pipeline.run_complete_pipeline(fetch=False, **paths)
    assert again["new_in_db"] == 0


async def test_fetch_step_runs_first(fake_llm, paths, monkeypatch):
    class FakeOrchestrator:
        async def fetch_all(self):
            return ["a", "b", "c"]

    monkeypatch.setattr(complete_pipeline, "build_orchestrator", FakeOrchestrator)
    fake_llm(_llm)
    report = await complete_pipeline.run_complete_pipeline(enhanced=True, max_articles=1, **paths)
    assert report["fetched"] == 3 and report["judged"] == 1


async def test_stops_when_every_judgment_fails(fake_llm, paths):
    fake_llm([RuntimeError("401")])
    with pytest.raises(RuntimeError, match="API key"):
        await complete_pipeline.run_complete_pipeline(fetch=False, **paths)


async def test_missing_articles_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        await complete_pipeline.run_complete_pipeline(fetch=False, articles_path=tmp_path / "x.md")


def _report(**extra):
    usage = {"llm_calls": 2, "tool_calls": 0, "prompt_tokens": 10, "completion_tokens": 5}
    return {
        "new_in_db": 1,
        "db_total": 5,
        "kept": 1,
        "judged": 3,
        "topics": ["LLM"],
        "filter_errors": 0,
        "usage": {"filter": usage, "writer": usage},
        "outputs": {"filtered": "f.md", "summary": "s.md", "newsletter": "n.md"},
        **extra,
    }


def _patch_run(monkeypatch, outcome):
    async def fake_run(**kwargs):
        fake_run.kwargs = kwargs
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(complete_pipeline, "run_complete_pipeline", fake_run)
    return fake_run


def test_main_prints_report(monkeypatch, capsys):
    fake_run = _patch_run(monkeypatch, _report(fetched=10, filter_errors=1))
    assert complete_pipeline.main(["--max-articles", "3", "--db", "x.db"]) == 0
    assert fake_run.kwargs == {
        "fetch": True,
        "enhanced": False,
        "max_articles": 3,
        "db_path": "x.db",
    }
    out = capsys.readouterr().out
    assert "Fetched:     10" in out and "LLM calls: 4" in out and "could not be judged" in out


def test_main_skip_fetch(monkeypatch, capsys):
    _patch_run(monkeypatch, _report())
    assert complete_pipeline.main(["--skip-fetch"]) == 0
    assert "Fetched" not in capsys.readouterr().out


def test_main_failure(monkeypatch):
    _patch_run(monkeypatch, RuntimeError("Every filter judgment failed"))
    assert complete_pipeline.main([]) == 1
