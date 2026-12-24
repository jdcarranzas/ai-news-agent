"""Tests for the fetch -> filter pipeline (no network, LLM mocked)."""

from datetime import datetime

import pytest

from src import pipeline
from src.models.article import Article
from src.storage.markdown_storage import MarkdownStorage

REPLY = '{"relevant": true, "relevance_score": 8, "reasoning": "AI", "key_topics": ["AI"]}'


@pytest.fixture
def articles_path(tmp_path):
    storage = MarkdownStorage(tmp_path / "articles")
    return storage.save(
        [Article("AI news", "https://a.example", datetime(2026, 1, 1), "x")], "all_articles.md"
    )


async def test_run_pipeline_skip_fetch(fake_llm, articles_path, tmp_path):
    fake_llm([REPLY])
    result = await pipeline.run_pipeline(
        fetch=False, articles_path=articles_path, output_path=tmp_path / "ctx" / "f.md"
    )
    assert result["total_output"] == 1
    assert (tmp_path / "ctx" / "f.md").exists()


async def test_run_pipeline_fetches_first(fake_llm, articles_path, tmp_path, monkeypatch):
    calls = []

    class FakeOrchestrator:
        async def fetch_all(self):
            calls.append("fetch")
            return ["a"]

    monkeypatch.setattr(pipeline, "build_orchestrator", FakeOrchestrator)
    fake_llm([REPLY])
    await pipeline.run_pipeline(articles_path=articles_path, output_path=tmp_path / "f.md")
    assert calls == ["fetch"]


async def test_enhanced_flag_selects_tool_agent(fake_llm, articles_path, tmp_path, monkeypatch):
    fake = fake_llm([REPLY])
    await pipeline.run_pipeline(
        fetch=False, enhanced=True, articles_path=articles_path, output_path=tmp_path / "f.md"
    )
    assert "tools" in fake.calls[0]


async def test_missing_input_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        await pipeline.run_pipeline(fetch=False, articles_path=tmp_path / "nope.md")


def _patch_run(monkeypatch, result):
    async def fake_run(**kwargs):
        fake_run.kwargs = kwargs
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(pipeline, "run_pipeline", fake_run)
    return fake_run


def _result(total_in=3, total_out=1, errors=0):
    return {
        "total_input": total_in,
        "total_output": total_out,
        "errors": errors,
        "output_path": "data/context/filtered_articles.md",
        "usage": {"llm_calls": 3, "tool_calls": 0, "prompt_tokens": 10, "completion_tokens": 5},
    }


def test_main_success_and_args(monkeypatch, capsys):
    fake_run = _patch_run(monkeypatch, _result(errors=1))
    assert pipeline.main(["--skip-fetch", "--enhanced", "--max-articles", "5"]) == 0
    assert fake_run.kwargs == {"fetch": False, "enhanced": True, "max_articles": 5}
    assert "Kept 1/3" in capsys.readouterr().out


def test_main_fails_when_every_judgment_failed(monkeypatch):
    _patch_run(monkeypatch, _result(total_in=2, total_out=0, errors=2))
    assert pipeline.main([]) == 1


def test_main_missing_file(monkeypatch):
    _patch_run(monkeypatch, FileNotFoundError("no file"))
    assert pipeline.main(["--skip-fetch"]) == 1
