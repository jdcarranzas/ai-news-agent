"""Tests for reading MarkdownStorage / NewsFilterAgent output back."""

from datetime import datetime

from src.models.article import Article
from src.parsers.article_markdown_parser import parse_articles_markdown
from src.storage.markdown_storage import MarkdownStorage


def test_roundtrip_with_markdown_storage(tmp_articles_dir):
    articles = [
        Article(
            "GPT --- the sequel",
            "https://a.example",
            datetime(2026, 1, 1),
            "hackernews",
            summary="Line with --- inside",
            score=42,
        ),
        Article("No summary", "https://b.example", datetime(2026, 1, 1), "rss"),
    ]
    path = MarkdownStorage(tmp_articles_dir).save(articles, "all.md")

    parsed = parse_articles_markdown(path.read_text(encoding="utf-8"))

    assert [(a["title"], a["url"], a["source"], a["score"], a["summary"]) for a in parsed] == [
        ("GPT --- the sequel", "https://a.example", "hackernews", 42, "Line with --- inside"),
        ("No summary", "https://b.example", "rss", 0, ""),
    ]
    assert parsed[0]["published_at"] == "2026-01-01 00:00"
    assert parsed[0]["relevance_score"] == 0 and parsed[0]["key_topics"] == []


def test_ignores_header_and_tolerates_missing_fields():
    content = "# News Articles\n\n**Total Articles:** 1\n\n---\n\n## Only a title\n\nSome text\n"
    (article,) = parse_articles_markdown(content)
    assert article["title"] == "Only a title" and article["summary"] == "Some text"
    assert article["url"] == "" and article["score"] == 0


def test_reads_filter_agent_fields():
    content = (
        "## GPT-5\n\n**URL:** https://g.example\n**Relevance Score:** 9/10\n"
        "**Reasoning:** Major release\n**Key Topics:** LLM, OpenAI\n\nSummary text\n"
    )
    (article,) = parse_articles_markdown(content)
    assert article["relevance_score"] == 9
    assert article["reasoning"] == "Major release"
    assert article["key_topics"] == ["LLM", "OpenAI"]
    assert article["summary"] == "Summary text"


def test_bad_score_becomes_zero():
    assert parse_articles_markdown("## T\n\n**Score:** lots\n")[0]["score"] == 0


def test_empty_content():
    assert parse_articles_markdown("") == []
