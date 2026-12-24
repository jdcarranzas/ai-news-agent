"""Live LLM checks — use the model + key from .env (a few cents at most).

Run explicitly with:  pytest -m llm -v
Auto-skipped when LITELLM_MODEL or a provider API key is missing.
"""

import pytest

from src.agents.base_agent import BaseAgent
from src.agents.enhanced_filter_agent import EnhancedFilterAgent
from src.agents.news_filter_agent import NewsFilterAgent

# One event loop for the whole module: LiteLLM caches its async HTTP client, and
# pytest-asyncio's default per-test loop would leave that client bound to a
# closed loop ("Event loop is closed") from the second async test onwards.
pytestmark = [pytest.mark.llm, pytest.mark.asyncio(loop_scope="module")]


def test_model_answers():
    class Ping(NewsFilterAgent):
        pass

    assert Ping()._call_llm("Reply with the single word: pong").strip()


@pytest.mark.parametrize(
    "article, expected",
    [
        (
            {
                "title": "OpenAI releases a new large language model with better reasoning",
                "summary": "The model beats previous versions on coding and math benchmarks.",
            },
            True,
        ),
        (
            {
                "title": "Best sourdough bread recipe for beginners",
                "summary": "Flour, water, salt and patience.",
            },
            False,
        ),
    ],
)
async def test_filter_agent_judges_obvious_cases(article, expected):
    agent = NewsFilterAgent()
    judgment = await agent._ajudge_relevance(article)
    assert "error" not in judgment, judgment["reasoning"]
    assert agent.is_relevant(judgment) is expected


async def test_enhanced_agent_can_call_calculator():
    agent = EnhancedFilterAgent()
    answer = await agent._acall_llm_with_tools(
        "Use the calculator tool to compute 1234 * 5678, then reply with just the number."
    )
    assert "7006652" in answer.replace(",", "")
    assert agent.usage.tool_calls >= 1
    assert isinstance(agent, BaseAgent)
