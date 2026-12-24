"""Tests for EnhancedFilterAgent (tool use, LLM mocked)."""

import json

from src.agents.enhanced_filter_agent import EnhancedFilterAgent
from src.agents.news_filter_agent import NewsFilterAgent
from tests.conftest import make_response, make_tool_call

FINAL = '{"relevant": true, "relevance_score": 7, "reasoning": "Used calculator: 25% growth", "key_topics": ["AI"]}'


def test_tools_are_registered():
    agent = EnhancedFilterAgent()
    assert isinstance(agent, NewsFilterAgent)
    assert [t["function"]["name"] for t in agent.tools] == ["calculator", "web_search"]
    assert set(agent.tool_functions) == {"calculator", "web_search"}
    assert "calculator" in agent.system_prompt


async def test_agent_uses_tool_then_answers(fake_llm):
    fake = fake_llm(
        [
            make_response(
                None,
                tool_calls=[make_tool_call("calculator", {"expression": "(1500-1200)/1200*100"})],
            ),
            FINAL,
        ]
    )
    agent = EnhancedFilterAgent()
    judgment = await agent._ajudge_relevance({"title": "AI startup grows from 1200 to 1500 users"})

    assert judgment["relevance_score"] == 7
    tool_turn = fake.calls[1]["messages"][-1]
    assert json.loads(tool_turn["content"])["result"] == 25.0
    assert fake.calls[0]["tools"] == agent.tools
    assert agent.usage.tool_calls == 1


def test_sync_path_uses_tools_too(fake_llm):
    fake = fake_llm(
        [
            make_response(None, tool_calls=[make_tool_call("web_search", {"query": "Acme AI"})]),
            FINAL,
        ]
    )
    judgment = EnhancedFilterAgent()._judge_relevance({"title": "Acme ships product"})
    assert judgment["relevant"] is True
    assert '"mock": true' in fake.calls[1]["messages"][-1]["content"]
