"""Tests for LLM reply parsing."""

import pytest

from src.agents.response_parsing import error_judgment, extract_json_object, normalize_judgment


@pytest.mark.parametrize(
    "text",
    [
        '{"relevant": true, "relevance_score": 8}',
        '```json\n{"relevant": true, "relevance_score": 8}\n```',
        '```\n{"relevant": true, "relevance_score": 8}\n```',
        'Sure! Here is my answer: {"relevant": true, "relevance_score": 8} Hope it helps.',
        'Thinking {not json} ... {"relevant": true, "relevance_score": 8}',
    ],
)
def test_extract_json_object(text):
    assert extract_json_object(text) == {"relevant": True, "relevance_score": 8}


@pytest.mark.parametrize("text", ["", "   ", "no json here", "[1, 2, 3]", "{broken"])
def test_extract_json_object_fails(text):
    with pytest.raises(ValueError):
        extract_json_object(text)


def test_normalize_coerces_types():
    judgment = normalize_judgment(
        {
            "relevant": "yes",
            "relevance_score": "8.6",
            "reasoning": "  multi\n line ",
            "key_topics": "LLM, agents ,",
        }
    )
    assert judgment == {
        "relevant": True,
        "relevance_score": 9,
        "reasoning": "multi line",
        "key_topics": ["LLM", "agents"],
    }


@pytest.mark.parametrize("score, expected", [(0, 1), (15, 10), (6, 6)])
def test_score_is_clamped(score, expected):
    raw = {"relevant": False, "relevance_score": score, "reasoning": "r"}
    assert normalize_judgment(raw)["relevance_score"] == expected


@pytest.mark.parametrize(
    "raw",
    [
        {"relevant": True, "reasoning": "missing score"},
        {"relevant": "maybe", "relevance_score": 5, "reasoning": "r"},
        {"relevant": True, "relevance_score": "high", "reasoning": "r"},
        {"relevant": [], "relevance_score": 5, "reasoning": "r"},
    ],
)
def test_normalize_rejects_bad_judgments(raw):
    with pytest.raises(ValueError):
        normalize_judgment(raw)


def test_normalize_misc_types():
    raw = {"relevant": 0, "relevance_score": 3, "reasoning": "r", "key_topics": 42}
    assert normalize_judgment(raw)["relevant"] is False
    assert normalize_judgment(raw)["key_topics"] == []
    assert normalize_judgment({**raw, "relevant": "No"})["relevant"] is False


def test_error_judgment_is_not_relevant():
    judgment = error_judgment("boom")
    assert judgment["relevant"] is False and judgment["error"] is True
    assert "boom" in judgment["reasoning"]
