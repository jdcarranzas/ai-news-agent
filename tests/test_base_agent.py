"""Tests for BaseAgent: template method, LLM helpers and the tool-calling loop."""

import json

import pytest

from src.agents.base_agent import AgentLLMError, BaseAgent
from tests.conftest import make_response, make_tool_call


class EchoAgent(BaseAgent):
    """Minimal concrete agent that records the order of template steps."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.steps = []

    async def _load_context(self, input_path):
        self.steps.append("load")
        return {"input": input_path}

    async def _process(self, context):
        self.steps.append("process")
        return {"answer": await self._acall_llm("hi"), **context}

    async def _save_result(self, result, output_path):
        self.steps.append("save")
        self.saved = (result, output_path)


def _tool_request(name="calculator", args=None, call_id="call_1"):
    return make_response(
        None, tool_calls=[make_tool_call(name, args or {"expression": "2+2"}, call_id)]
    )


# ------------------------------------------------------------------ config
def test_model_from_env_or_argument(monkeypatch):
    assert EchoAgent().model == "fake/test-model"
    assert EchoAgent(model="openai/gpt-4.1-nano").model == "openai/gpt-4.1-nano"


def test_missing_model_raises(monkeypatch):
    monkeypatch.delenv("LITELLM_MODEL")
    monkeypatch.setattr("src.agents.base_agent.load_dotenv", lambda: None)
    with pytest.raises(ValueError, match="LITELLM_MODEL"):
        EchoAgent()


def test_base_agent_is_abstract():
    with pytest.raises(TypeError):
        BaseAgent()


# ------------------------------------------------------------------ template
async def test_execute_runs_steps_in_order(fake_llm):
    fake_llm(["hello!"])
    agent = EchoAgent()
    result = await agent.execute("in.md", "out.md")

    assert agent.steps == ["load", "process", "save"]
    assert agent.saved == ({"answer": "hello!", "input": "in.md"}, "out.md")
    assert result["success"] is True
    assert result["usage"] == {
        "llm_calls": 1,
        "tool_calls": 0,
        "prompt_tokens": 10,
        "completion_tokens": 5,
    }


# ------------------------------------------------------------------ plain calls
def test_call_llm_builds_messages_and_kwargs(fake_llm):
    fake = fake_llm(["pong"])
    assert EchoAgent(temperature=0.3)._call_llm("ping", system="be brief") == "pong"

    kwargs = fake.calls[0]
    assert kwargs["model"] == "fake/test-model"
    assert kwargs["messages"] == [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "ping"},
    ]
    assert kwargs["temperature"] == 0.3
    assert kwargs["drop_params"] is True
    assert "tools" not in kwargs


async def test_none_content_becomes_empty_string(fake_llm):
    fake_llm([make_response(None)])
    assert await EchoAgent()._acall_llm("x") == ""


def test_provider_errors_are_wrapped(fake_llm):
    fake_llm([RuntimeError("401 invalid api key")])
    with pytest.raises(AgentLLMError, match="invalid api key"):
        EchoAgent()._call_llm("x")


async def test_async_provider_errors_are_wrapped(fake_llm):
    fake_llm([TimeoutError("slow")])
    with pytest.raises(AgentLLMError):
        await EchoAgent()._acall_llm("x")


# ------------------------------------------------------------------ tool loop
def _agent_with_calculator():
    agent = EchoAgent()
    agent.register_tool(
        {"type": "function", "function": {"name": "calculator", "parameters": {}}},
        lambda expression: {"success": True, "result": eval(expression)},  # noqa: S307 - test only
    )
    return agent


def test_tool_loop_sync(fake_llm):
    fake = fake_llm([_tool_request(), "The answer is 4"])
    agent = _agent_with_calculator()

    assert agent._call_llm_with_tools("what is 2+2?") == "The answer is 4"

    second_call = fake.calls[1]["messages"]
    assert second_call[-2]["role"] == "assistant"
    assert second_call[-2]["tool_calls"][0]["function"]["name"] == "calculator"
    assert second_call[-1] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "name": "calculator",
        "content": json.dumps({"success": True, "result": 4}),
    }
    assert fake.calls[0]["tools"] == agent.tools
    assert agent.usage.llm_calls == 2 and agent.usage.tool_calls == 1


async def test_tool_loop_async_with_parallel_calls(fake_llm):
    request = make_response(
        None,
        tool_calls=[
            make_tool_call("calculator", {"expression": "1+1"}, "a"),
            make_tool_call("calculator", {"expression": "2*3"}, "b"),
        ],
    )
    fake = fake_llm([request, "done"])
    assert await _agent_with_calculator()._acall_llm_with_tools("q") == "done"
    tool_turns = [m for m in fake.calls[1]["messages"] if m["role"] == "tool"]
    assert [json.loads(m["content"])["result"] for m in tool_turns] == [2, 6]


@pytest.mark.parametrize(
    "call, error",
    [
        (make_tool_call("unknown_tool", {}), "unknown tool"),
        (make_tool_call("calculator", "{not json"), "invalid JSON"),
        (make_tool_call("calculator", "[1, 2]"), "JSON object"),
        (make_tool_call("calculator", {"wrong_arg": 1}), "TypeError"),
    ],
)
def test_tool_errors_are_sent_back_to_the_model(fake_llm, call, error):
    fake = fake_llm([make_response(None, tool_calls=[call]), "recovered"])
    assert _agent_with_calculator()._call_llm_with_tools("q") == "recovered"
    result = json.loads(fake.calls[1]["messages"][-1]["content"])
    assert result["success"] is False and error in result["error"]


async def test_async_tool_functions(fake_llm):
    async def lookup(term):
        return {"success": True, "definition": f"{term} means something"}

    agent = EchoAgent()
    agent.register_tool({"type": "function", "function": {"name": "lookup"}}, lookup)

    fake = fake_llm([_tool_request("lookup", {"term": "RAG"}), "ok"])
    assert await agent._acall_llm_with_tools("q") == "ok"
    assert "RAG means something" in fake.calls[1]["messages"][-1]["content"]

    # the blocking loop can't await, so it reports an error to the model instead
    fake = fake_llm([_tool_request("lookup", {"term": "RAG"}), "ok"])
    assert agent._call_llm_with_tools("q") == "ok"
    assert "async tool" in fake.calls[1]["messages"][-1]["content"]


async def test_async_tool_exception(fake_llm):
    async def broken(**_):
        raise RuntimeError("tool down")

    agent = EchoAgent()
    agent.register_tool({"type": "function", "function": {"name": "broken"}}, broken)
    fake = fake_llm([_tool_request("broken", {}), "ok"])
    assert await agent._acall_llm_with_tools("q") == "ok"
    assert "tool down" in fake.calls[1]["messages"][-1]["content"]


@pytest.mark.parametrize("use_async", [False, True])
async def test_tool_loop_is_capped(fake_llm, use_async):
    fake_llm(lambda _kwargs: _tool_request())  # model never stops calling tools
    agent = _agent_with_calculator()
    with pytest.raises(AgentLLMError, match="exceeded"):
        if use_async:
            await agent._acall_llm_with_tools("q")
        else:
            agent._call_llm_with_tools("q")
    assert agent.usage.llm_calls == BaseAgent.MAX_TOOL_ROUNDS


def test_register_tool_function_for_existing_schema():
    agent = EchoAgent(tools=[{"type": "function", "function": {"name": "f"}}])
    agent.register_tool_function("f", len)
    assert agent.tool_functions == {"f": len} and len(agent.tools) == 1
