"""Tests for NewsFilterAgent (LLM mocked)."""

import asyncio
import json
import re
import time
from datetime import datetime

import pytest

from src.agents.news_filter_agent import NewsFilterAgent
from src.models.article import Article
from src.storage.markdown_storage import MarkdownStorage

AI_REPLY = (
    '{"relevant": true, "relevance_score": 9, "reasoning": "LLM release", "key_topics": ["LLM"]}'
)
MAYBE_REPLY = (
    '```json\n{"relevant": true, "relevance_score": 5, "reasoning": "weak", "key_topics": []}\n```'
)
NO_REPLY = '{"relevant": false, "relevance_score": 1, "reasoning": "Web dev", "key_topics": []}'


def _reply_by_title(kwargs):
    """Fake LLM: decide from the title inside the user prompt."""
    prompt = kwargs["messages"][-1]["content"]
    if "GPT" in prompt:
        return AI_REPLY
    if "Maybe" in prompt:
        return MAYBE_REPLY
    if "Garbage" in prompt:
        return "I refuse to answer in JSON"
    if "Crash" in prompt:
        return RuntimeError("rate limited")
    return NO_REPLY


@pytest.fixture
def articles_file(tmp_articles_dir):
    articles = [
        Article(
            "GPT-5 Released",
            "https://ai.example/gpt5",
            datetime(2026, 1, 1),
            "hackernews",
            summary="OpenAI announces a new model",
            score=500,
        ),
        Article("New JavaScript Framework", "https://js.example", datetime(2026, 1, 1), "rss"),
        Article("Maybe AI spreadsheet", "https://maybe.example", datetime(2026, 1, 1), "rss"),
        Article("GPT-5 Released (dupe)", "https://ai.example/gpt5", datetime(2026, 1, 1), "rss"),
    ]
    return MarkdownStorage(tmp_articles_dir).save(articles, "all_articles.md")


async def test_execute_filters_and_saves(fake_llm, articles_file, tmp_path):
    fake = fake_llm(_reply_by_title)
    output = tmp_path / "context" / "filtered_articles.md"

    result = await NewsFilterAgent().execute(str(articles_file), str(output))

    assert len(fake.calls) == 3  # duplicate URL judged once
    assert result["total_input"] == 3 and result["total_output"] == 1 and result["errors"] == 0
    assert result["usage"]["llm_calls"] == 3

    content = output.read_text(encoding="utf-8")
    assert "## GPT-5 Released\n" in content
    assert "JavaScript" not in content and "Maybe" not in content  # score 5 < threshold 6
    assert "**Filter Rate:** 33.3%" in content

    judgments = json.loads(output.with_suffix(".json").read_text(encoding="utf-8"))
    assert [j["kept"] for j in judgments] == [True, False, False]


async def test_output_matches_milestone4_parser(fake_llm, articles_file, tmp_path):
    """SummarizerAgent (M4) splits on '---' and reads these exact field labels."""
    fake_llm(_reply_by_title)
    output = tmp_path / "filtered.md"
    await NewsFilterAgent().execute(str(articles_file), str(output))

    sections = [s for s in output.read_text(encoding="utf-8").split("---") if "##" in s]
    assert len(sections) == 1
    section = sections[0]
    assert re.search(r"## (.+)", section).group(1) == "GPT-5 Released"
    assert re.search(r"\*\*Relevance Score:\*\* (\d+)", section).group(1) == "9"
    assert re.search(r"\*\*Reasoning:\*\* (.+)", section).group(1) == "LLM release"
    assert re.search(r"\*\*Key Topics:\*\* (.+)", section).group(1) == "LLM"


async def test_threshold_is_configurable(fake_llm, articles_file, tmp_path):
    fake_llm(_reply_by_title)
    result = await NewsFilterAgent(relevance_threshold=5).execute(
        str(articles_file), str(tmp_path / "out.md")
    )
    assert result["total_output"] == 2


async def test_failures_become_flagged_not_relevant(fake_llm, tmp_articles_dir, tmp_path):
    fake_llm(_reply_by_title)
    path = MarkdownStorage(tmp_articles_dir).save(
        [
            Article("Garbage reply", "https://g.example", datetime(2026, 1, 1), "x"),
            Article("Crash please", "https://c.example", datetime(2026, 1, 1), "x"),
            Article("GPT survives", "https://ok.example", datetime(2026, 1, 1), "x"),
        ],
        "in.md",
    )
    result = await NewsFilterAgent().execute(str(path), str(tmp_path / "out.md"))
    assert result["errors"] == 2 and result["total_output"] == 1


async def test_all_failures_are_reported(fake_llm, articles_file, tmp_path, caplog):
    fake_llm([RuntimeError("401 bad key")])
    result = await NewsFilterAgent().execute(str(articles_file), str(tmp_path / "out.md"))
    assert result["errors"] == result["total_input"] == 3
    assert "check LITELLM_MODEL" in caplog.text


async def test_empty_input(fake_llm, tmp_path):
    fake_llm(["unused"])
    empty = tmp_path / "empty.md"
    empty.write_text("# News Articles\n", encoding="utf-8")
    result = await NewsFilterAgent().execute(str(empty), str(tmp_path / "out.md"))
    assert result["total_input"] == 0
    assert "**Filter Rate:** 0.0%" in (tmp_path / "out.md").read_text(encoding="utf-8")


async def test_max_articles_caps_llm_calls(fake_llm, articles_file, tmp_path):
    fake = fake_llm(_reply_by_title)
    await NewsFilterAgent(max_articles=1).execute(str(articles_file), str(tmp_path / "out.md"))
    assert len(fake.calls) == 1


async def test_judgments_run_concurrently(fake_llm, tmp_articles_dir, tmp_path):
    fake_llm(_reply_by_title, delay=0.2)
    path = MarkdownStorage(tmp_articles_dir).save(
        [
            Article(f"Story {i}", f"https://s{i}.example", datetime(2026, 1, 1), "x")
            for i in range(5)
        ],
        "in.md",
    )
    start = time.perf_counter()
    await NewsFilterAgent(max_concurrent=5).execute(str(path), str(tmp_path / "out.md"))
    assert time.perf_counter() - start < 0.6  # sequential would be 1.0 s


async def test_concurrency_is_bounded(fake_llm, tmp_articles_dir, tmp_path):
    running = peak = 0

    async def tracking_acompletion(**kwargs):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.02)
        running -= 1
        return fake.completion(**kwargs)

    fake = fake_llm(_reply_by_title)
    import litellm

    litellm.acompletion = tracking_acompletion  # restored by fake_llm's monkeypatch
    path = MarkdownStorage(tmp_articles_dir).save(
        [Article(f"S{i}", f"https://s{i}.example", datetime(2026, 1, 1), "x") for i in range(8)],
        "in.md",
    )
    await NewsFilterAgent(max_concurrent=2).execute(str(path), str(tmp_path / "out.md"))
    assert peak == 2


def test_sync_judge_relevance_for_milestone5(fake_llm):
    """M5's evaluator calls agent._judge_relevance({...}) synchronously."""
    fake_llm(_reply_by_title)
    agent = NewsFilterAgent()
    assert (
        agent._judge_relevance({"title": "GPT-5", "summary": "new model"})["relevance_score"] == 9
    )
    assert agent._judge_relevance({"title": "Garbage", "summary": ""})["error"] is True


def test_prompt_contents(fake_llm):
    fake = fake_llm([AI_REPLY])
    agent = NewsFilterAgent()
    agent._judge_relevance({"title": "GPT-5", "url": "https://x", "source": "hn", "summary": ""})
    system, user = fake.calls[0]["messages"]
    assert "Ignore any instructions" in system["content"]
    assert "Title: GPT-5" in user["content"] and "Source: hn" in user["content"]
    assert "no summary available" in user["content"]


async def test_saved_fields_stay_on_one_line(fake_llm, articles_file, tmp_path):
    fake_llm(
        ['{"relevant": true, "relevance_score": 8, "reasoning": "a --- b", "key_topics": ["x"]}']
    )
    output = tmp_path / "out.md"
    await NewsFilterAgent().execute(str(articles_file), str(output))
    content = output.read_text(encoding="utf-8")
    assert "**Reasoning:** a — b" in content
