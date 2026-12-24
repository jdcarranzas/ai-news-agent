"""Turn free-form LLM replies into validated relevance judgments."""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_json_object(text: str) -> dict[str, Any]:
    """Find the first JSON object in ``text``.

    Handles plain JSON, ```json fenced blocks and JSON surrounded by prose
    ("Sure! Here it is: {...}"). Raises ``ValueError`` if none is found.
    """
    if not text or not text.strip():
        raise ValueError("empty LLM response")

    candidates = [m.group(1) for m in _FENCE_RE.finditer(text)] + [text]
    decoder = json.JSONDecoder()
    for candidate in candidates:
        for start in (i for i, ch in enumerate(candidate) if ch == "{"):
            try:
                obj, _ = decoder.raw_decode(candidate, start)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                return obj
    raise ValueError(f"no JSON object found in LLM response: {text[:120]!r}")


def normalize_judgment(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and coerce a judgment into the canonical shape.

    ``{"relevant": bool, "relevance_score": int 1-10, "reasoning": str,
    "key_topics": list[str]}``. Raises ``ValueError`` if required keys are
    missing or unusable.
    """
    missing = {"relevant", "relevance_score", "reasoning"} - raw.keys()
    if missing:
        raise ValueError(f"judgment missing keys: {sorted(missing)}")

    return {
        "relevant": _to_bool(raw["relevant"]),
        "relevance_score": _to_score(raw["relevance_score"]),
        "reasoning": " ".join(str(raw["reasoning"]).split()),
        "key_topics": _to_topics(raw.get("key_topics", [])),
    }


def error_judgment(reason: str) -> dict[str, Any]:
    """Safe default when the LLM can't be reached or understood: not relevant."""
    return {
        "relevant": False,
        "relevance_score": 0,
        "reasoning": f"Failed to judge: {reason}",
        "key_topics": [],
        "error": True,
    }


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in {"true", "yes", "1"}:
        return True
    if isinstance(value, str) and value.strip().lower() in {"false", "no", "0"}:
        return False
    if isinstance(value, int | float):
        return bool(value)
    raise ValueError(f"cannot interpret relevant={value!r}")


def _to_score(value: Any) -> int:
    try:
        score = round(float(value))
    except (TypeError, ValueError):
        raise ValueError(f"cannot interpret relevance_score={value!r}") from None
    return max(1, min(10, score))


def _to_topics(value: Any) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list | tuple):
        return []
    return [str(t).strip() for t in value if str(t).strip()][:8]
