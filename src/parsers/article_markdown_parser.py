"""Read back the markdown files written by MarkdownStorage."""

from __future__ import annotations

import re
from typing import Any

_SEPARATOR_RE = re.compile(r"^\s*---\s*$", re.MULTILINE)
_TITLE_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_FIELD_RE = re.compile(r"^\*\*(?P<key>[^*]+):\*\*\s*(?P<value>.*?)\s*$", re.MULTILINE)


def parse_articles_markdown(content: str) -> list[dict[str, Any]]:
    """Parse ``## Title`` sections (with ``**Key:** value`` fields) into dicts.

    Returns dicts with ``title``, ``url``, ``source``, ``score``, ``summary``
    (the free text of the section) and — for files written by NewsFilterAgent —
    ``relevance_score``, ``reasoning`` and ``key_topics`` (empty otherwise).
    Sections without a ``##`` heading — like the file header — are ignored.
    Splitting only on lines that are exactly ``---`` means a ``---`` inside a
    title or summary doesn't break parsing.
    """
    articles = []
    for section in _SEPARATOR_RE.split(content):
        title_match = _TITLE_RE.search(section)
        if not title_match:
            continue
        fields = {m["key"].strip().lower(): m["value"] for m in _FIELD_RE.finditer(section)}
        body = [
            line.strip()
            for line in section[title_match.end() :].splitlines()
            if line.strip() and not line.lstrip().startswith(("**", "#"))
        ]
        articles.append(
            {
                "title": title_match.group(1),
                "url": fields.get("url", ""),
                "source": fields.get("source", ""),
                "published_at": fields.get("published", ""),
                "score": _to_int(fields.get("score")),
                "summary": " ".join(body),
                # Present in NewsFilterAgent output (filtered_articles.md):
                "relevance_score": _to_int((fields.get("relevance score") or "").split("/")[0]),
                "reasoning": fields.get("reasoning", ""),
                "key_topics": [
                    t.strip() for t in fields.get("key topics", "").split(",") if t.strip()
                ],
            }
        )
    return articles


def _to_int(value: str | None) -> int:
    try:
        return int(value) if value else 0
    except ValueError:
        return 0
