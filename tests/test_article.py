"""Tests for the Article model."""

from datetime import datetime

import pytest

from src.models.article import Article


def test_article_creation(sample_article_kwargs):
    article = Article(**sample_article_kwargs)
    assert article.title == "Sample article for tests"
    assert article.url == "https://example.com/sample"
    assert article.summary == ""
    assert article.score == 0


@pytest.mark.parametrize("field", ["title", "url"])
@pytest.mark.parametrize("bad_value", ["", "   "])
def test_article_validation(sample_article_kwargs, field, bad_value):
    sample_article_kwargs[field] = bad_value
    with pytest.raises(ValueError):
        Article(**sample_article_kwargs)


def test_article_to_markdown():
    article = Article(
        title="Test Article",
        url="https://test.com",
        published_at=datetime(2026, 1, 2, 3, 4),
        source="test",
        summary="Test summary",
        score=42,
    )
    md = article.to_markdown()
    assert md.startswith("## Test Article")
    assert "**URL:** https://test.com" in md
    assert "**Source:** test" in md
    assert "**Published:** 2026-01-02 03:04" in md
    assert "**Score:** 42" in md
    assert "Test summary" in md
