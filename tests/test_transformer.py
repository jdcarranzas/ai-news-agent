"""Tests for ArticleTransformer (SRP: transformation only)."""

import time
from datetime import datetime, timezone

from src.transformers.article_transformer import ArticleTransformer


def test_transform_hackernews(transformer):
    items = [
        {
            "title": "A",
            "url": "https://a.example",
            "time": 1767268800,
            "score": 7,
            "text": "<p>Hi &amp; bye</p>",
        },
        {"title": "Ask HN: no url", "time": 1767268800},
        None,
    ]
    articles = transformer.transform_hackernews(items)

    assert len(articles) == 1
    article = articles[0]
    assert article.source == "hackernews"
    assert article.score == 7
    assert article.summary == "Hi & bye"
    assert article.published_at == datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_transform_rss(transformer):
    entries = [
        {
            "title": " RSS ",
            "link": "https://r.example",
            "summary": "<b>x</b>" * 300,
            "published_parsed": time.gmtime(1767268800),
        },
        {"title": "no link"},
        {"link": "https://no-title.example"},
    ]
    articles = transformer.transform_rss(entries)

    assert [a.title for a in articles] == ["RSS"]
    assert articles[0].source == "rss"
    assert len(articles[0].summary) == 200
    assert articles[0].published_at == datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)


def test_transform_records_is_generic(transformer):
    """Any future source can reuse this without the transformer changing (OCP)."""
    records = [
        {"title": "Repo", "url": "https://g.example", "summary": "desc", "score": "42"},
        {"title": "", "url": "https://skip.example"},
        {"title": "bad score", "url": "https://s.example", "score": "not-a-number"},
    ]
    articles = transformer.transform_records(records, source="anything")

    assert [a.title for a in articles] == ["Repo"]
    assert articles[0].source == "anything"
    assert articles[0].score == 42
    age = datetime.now(tz=timezone.utc) - articles[0].published_at
    assert age.total_seconds() < 60  # missing date -> now


def test_clean_summary():
    assert ArticleTransformer.clean_summary("<i>a</i> &lt;b&gt;", max_chars=5) == "a <b>"
