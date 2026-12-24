"""Tests for SummarizerAgent (LLM mocked, SearchSkill faked)."""

import pytest

from src.agents.summarizer_agent import OTHER_TOPIC, SummarizerAgent


class FakeSkill:
    """Stands in for SearchSkill: async context manager + search()."""

    def __init__(self, results=None, fail_on_enter=False):
        self.results = results or {}
        self.fail_on_enter = fail_on_enter
        self.queries = []

    async def __aenter__(self):
        if self.fail_on_enter:
            raise RuntimeError("MCP server not available")
        return self

    async def __aexit__(self, *exc):
        return None

    async def search(self, query, limit=10):
        self.queries.append((query, limit))
        return {"success": True, "articles": self.results.get(query, [])}


FILTERED_MD = """# Filtered AI/ML Articles

**Total Input:** 5
**Total Output:** 4

---

## GPT-6 announced

**URL:** https://n/gpt6
**Relevance Score:** 10/10
**Reasoning:** Major LLM release
**Key Topics:** LLM, OpenAI

---

## Small model beats big one

**URL:** https://n/small
**Relevance Score:** 8/10
**Reasoning:** Efficient LLM research
**Key Topics:** llm, research

---

## Robot learns to cook

**URL:** https://n/robot
**Relevance Score:** 7/10
**Reasoning:** Robotics + RL
**Key Topics:** Robotics

---

## Untagged AI story

**URL:** https://n/untagged
**Relevance Score:** 6/10
**Reasoning:** AI tooling
**Key Topics:**

---
"""


@pytest.fixture
def filtered_file(tmp_path):
    path = tmp_path / "filtered_articles.md"
    path.write_text(FILTERED_MD, encoding="utf-8")
    return path


def _reply(kwargs):
    prompt = kwargs["messages"][-1]["content"]
    return f"Summary for {prompt.splitlines()[0].removeprefix('Topic: ')}."


async def test_execute_groups_summarises_and_saves(fake_llm, filtered_file, tmp_path):
    fake = fake_llm(_reply)
    skill = FakeSkill(
        {
            "LLM": [
                {"title": "Older LLM story", "url": "https://old/llm"},
                {"title": "GPT-6 announced", "url": "https://n/gpt6"},  # today's -> excluded
            ]
        }
    )
    output = tmp_path / "summary.md"

    result = await SummarizerAgent(search_skill=skill).execute(str(filtered_file), str(output))

    assert result["total_articles"] == 4
    assert result["topics"] == ["LLM", "Robotics", OTHER_TOPIC]
    assert len(fake.calls) == 3
    assert [q for q, _ in skill.queries] == ["LLM", "Robotics"]  # "Other" isn't searched

    content = output.read_text(encoding="utf-8")
    assert "## LLM (2 articles)" in content and "Summary for LLM." in content
    assert "- [GPT-6 announced](https://n/gpt6) — relevance 10/10" in content
    assert "**Related in archive:**\n- [Older LLM story](https://old/llm)" in content
    assert content.count("Older LLM story") == 1


async def test_related_context_reaches_the_prompt(fake_llm, filtered_file, tmp_path):
    fake = fake_llm(_reply)
    skill = FakeSkill({"LLM": [{"title": "Older LLM story", "url": "https://old/llm"}]})
    await SummarizerAgent(search_skill=skill).execute(str(filtered_file), str(tmp_path / "s.md"))
    llm_prompt = next(
        c["messages"][-1]["content"]
        for c in fake.calls
        if "Topic: LLM" in c["messages"][-1]["content"]
    )
    assert "Related coverage already in our archive" in llm_prompt
    assert "GPT-6 announced (relevance 10/10): Major LLM release" in llm_prompt
    assert "Use ONLY the facts" in fake.calls[0]["messages"][0]["content"]


async def test_works_without_mcp(fake_llm, filtered_file, tmp_path):
    fake_llm(_reply)
    agent = SummarizerAgent(search_skill=FakeSkill(fail_on_enter=True))
    result = await agent.execute(str(filtered_file), str(tmp_path / "s.md"))
    assert result["topics"] == ["LLM", "Robotics", OTHER_TOPIC]
    assert "Related in archive" not in (tmp_path / "s.md").read_text(encoding="utf-8")


async def test_llm_failure_keeps_other_topics(fake_llm, filtered_file, tmp_path):
    def flaky(kwargs):
        return RuntimeError("boom") if "Robotics" in kwargs["messages"][-1]["content"] else "ok"

    fake_llm(flaky)
    await SummarizerAgent(search_skill=FakeSkill()).execute(
        str(filtered_file), str(tmp_path / "s.md")
    )
    content = (tmp_path / "s.md").read_text(encoding="utf-8")
    assert "_Summary unavailable (LLM error)._" in content and "\nok\n" in content


async def test_no_articles(fake_llm, tmp_path):
    fake = fake_llm(["unused"])
    empty = tmp_path / "f.md"
    empty.write_text("# Filtered AI/ML Articles\n\n**Total Output:** 0\n", encoding="utf-8")
    result = await SummarizerAgent(search_skill=FakeSkill()).execute(
        str(empty), str(tmp_path / "s.md")
    )
    assert result["total_articles"] == 0 and fake.calls == []
    assert "No AI/ML-relevant articles today" in (tmp_path / "s.md").read_text(encoding="utf-8")


def test_group_by_topic_merges_small_groups():
    agent = SummarizerAgent(search_skill=FakeSkill(), max_topics=3)
    articles = (
        [{"key_topics": ["LLM"], "relevance_score": s} for s in (6, 9)]
        + [{"key_topics": ["llm"], "relevance_score": 7}]
        + [{"key_topics": ["Vision"]}] * 2
        + [{"key_topics": ["Robotics"]}, {"key_topics": ["Policy"]}]
    )
    groups = agent.group_by_topic(articles)
    assert list(groups) == ["LLM", "Vision", OTHER_TOPIC]
    assert [a["relevance_score"] for a in groups["LLM"]] == [9, 7, 6]
    assert len(groups[OTHER_TOPIC]) == 2


def test_group_by_topic_without_overflow():
    agent = SummarizerAgent(search_skill=FakeSkill(), max_topics=5)
    groups = agent.group_by_topic([{"key_topics": ["A"]}, {"key_topics": ["B"]}])
    assert list(groups) == ["A", "B"]


async def test_related_search_can_be_disabled(fake_llm, filtered_file, tmp_path):
    fake_llm(_reply)
    skill = FakeSkill()
    await SummarizerAgent(search_skill=skill, related_limit=0).execute(
        str(filtered_file), str(tmp_path / "s.md")
    )
    assert skill.queries == []
