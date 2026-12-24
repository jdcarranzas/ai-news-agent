"""Web search tool (mock).

The curriculum keeps search mocked so no extra API key is needed. Results are
deterministic and clearly labelled as mock data so the LLM (and anyone reading
the output) can't mistake them for real sources.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

MAX_RESULTS = 10


def web_search(query: str, num_results: int = 3) -> dict[str, Any]:
    """Return ``num_results`` mock results for ``query`` (clamped to 1-10)."""
    query = (query or "").strip()
    if not query:
        return {"success": False, "error": "query must not be empty", "query": query}

    num_results = max(1, min(int(num_results), MAX_RESULTS))
    results = [
        {
            "title": f"[mock] Result {i} for: {query}",
            "url": f"https://example.com/search?q={quote_plus(query)}&r={i}",
            "snippet": f"Mock search result {i} for '{query}'. Replace with a real search API.",
        }
        for i in range(1, num_results + 1)
    ]
    return {
        "success": True,
        "mock": True,
        "query": query,
        "num_results": num_results,
        "results": results,
    }


WEB_SEARCH_SCHEMA = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": (
            "Search the web for context about a topic, company or product. "
            "NOTE: currently returns mock results."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "num_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-10)",
                    "default": 3,
                },
            },
            "required": ["query"],
        },
    },
}


if __name__ == "__main__":
    print(web_search("latest AI news"))
