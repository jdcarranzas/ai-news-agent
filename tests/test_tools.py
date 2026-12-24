"""Tests for the LLM tools."""

import pytest

from src.tools.calculator import CALCULATOR_SCHEMA, calculator
from src.tools.web_search import WEB_SEARCH_SCHEMA, web_search


@pytest.mark.parametrize(
    "expression, expected",
    [
        ("2 + 2", 4),
        ("10 * 5 + 3", 53),
        ("(1500 - 1200) / 1200 * 100", 25.0),
        ("2 ** 10", 1024),
        ("-3 + +1", -2),
        ("7 // 2 + 7 % 2", 4),
        ("sqrt(16) + abs(-2)", 6.0),
        ("round(pi, 2)", 3.14),
        ("max(1, 5, 3)", 5),
    ],
)
def test_calculator_evaluates(expression, expected):
    result = calculator(expression)
    assert result == {"success": True, "result": expected, "expression": expression}


@pytest.mark.parametrize(
    "expression",
    [
        "().__class__.__base__.__subclasses__()",  # escapes the curriculum's eval()
        "__import__('os').system('echo hacked')",
        "open('secrets.txt')",
        "x + 1",
        "'a' * 3",
        "lambda: 1",
        "round(1.5, ndigits=1)",
        "9 ** 9 ** 9",  # would hang without the exponent cap
        "1 / 0",
        "2 +",
        "1" * 300,
    ],
)
def test_calculator_rejects_unsafe_or_invalid(expression):
    result = calculator(expression)
    assert result["success"] is False
    assert result["error"]


def test_web_search_mock():
    result = web_search("latest AI news", num_results=2)
    assert result["success"] and result["mock"]
    assert len(result["results"]) == 2
    assert result["results"][0]["url"].startswith("https://example.com/search?q=latest+AI+news")


@pytest.mark.parametrize("n, expected", [(0, 1), (3, 3), (50, 10)])
def test_web_search_clamps_results(n, expected):
    assert web_search("x", num_results=n)["num_results"] == expected


def test_web_search_empty_query():
    assert web_search("  ")["success"] is False


@pytest.mark.parametrize(
    "schema, name", [(CALCULATOR_SCHEMA, "calculator"), (WEB_SEARCH_SCHEMA, "web_search")]
)
def test_schemas_are_openai_style(schema, name):
    assert schema["type"] == "function"
    assert schema["function"]["name"] == name
    params = schema["function"]["parameters"]
    assert params["type"] == "object"
    assert set(params["required"]) <= set(params["properties"])
