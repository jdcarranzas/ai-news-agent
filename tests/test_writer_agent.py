"""Tests for WriterAgent (LLM mocked)."""

import pytest

from src.agents.writer_agent import WriterAgent

SUMMARY = """# AI/ML Daily Digest - Summary

**Total Articles:** 2

---

## LLM (2 articles)

Two big model releases.

**Articles:**
- [GPT-6 announced](https://n/gpt6) — relevance 10/10
"""


@pytest.fixture
def summary_file(tmp_path):
    path = tmp_path / "summary.md"
    path.write_text(SUMMARY, encoding="utf-8")
    return path


async def test_writes_newsletter(fake_llm, summary_file, tmp_path):
    fake = fake_llm(
        [
            "# Some Title The model added\n\nHello readers!\n\n## 🤖 LLM\n[GPT-6 announced](https://n/gpt6)"
        ]
    )
    output = tmp_path / "out" / "newsletter.md"

    await WriterAgent().execute(str(summary_file), str(output))

    content = output.read_text(encoding="utf-8")
    assert content.startswith("# AI/ML Daily Newsletter - ")
    assert "Some Title" not in content  # model's own H1 removed
    assert "[GPT-6 announced](https://n/gpt6)" in content
    assert "model: fake/test-model" in content

    system, user = fake.calls[0]["messages"]
    assert "Never invent facts" in system["content"]
    assert "[GPT-6 announced](https://n/gpt6)" in user["content"]


async def test_empty_digest_skips_llm(fake_llm, tmp_path):
    fake = fake_llm(["unused"])
    summary = tmp_path / "s.md"
    summary.write_text("# Digest\n\n**Total Articles:** 0\n", encoding="utf-8")
    await WriterAgent().execute(str(summary), str(tmp_path / "n.md"))
    assert fake.calls == []
    assert "No AI/ML-relevant stories" in (tmp_path / "n.md").read_text(encoding="utf-8")


async def test_unknown_format_still_calls_llm(fake_llm, tmp_path):
    fake = fake_llm(["Body"])
    summary = tmp_path / "s.md"
    summary.write_text("free text digest", encoding="utf-8")
    await WriterAgent().execute(str(summary), str(tmp_path / "n.md"))
    assert len(fake.calls) == 1
