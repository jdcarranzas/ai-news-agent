"""Base class for AI agents (Template Method + LiteLLM helpers)."""

from __future__ import annotations

import inspect
import json
import logging
import os
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import litellm
from dotenv import load_dotenv

logger = logging.getLogger(__name__)


class AgentLLMError(RuntimeError):
    """The LLM call failed (auth, network, provider error, stuck tool loop...)."""


@dataclass
class LLMUsage:
    """Running totals so each run can report how much it cost."""

    llm_calls: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def as_dict(self) -> dict[str, int]:
        return dict(self.__dict__)


class BaseAgent(ABC):
    """Base class for all agents.

    ``execute()`` is a Template Method: load context -> process -> save.
    Subclasses implement the three steps; the LLM plumbing lives here.

    The model comes from ``LITELLM_MODEL`` (``.env``) unless passed explicitly,
    so the same code runs on OpenAI, Anthropic, Gemini... via LiteLLM.

    Both sync (``_call_llm``) and async (``_acall_llm``) helpers are provided:
    the sync ones keep the curriculum's M4/M5 code working, the async ones let
    agents judge many articles concurrently without blocking the event loop.
    """

    MAX_TOOL_ROUNDS = 10

    def __init__(
        self,
        model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        *,
        temperature: float = 0.0,
        timeout_seconds: float = 60.0,
        num_retries: int = 2,
    ) -> None:
        load_dotenv()  # never overrides variables that are already set
        self.model = model or os.getenv("LITELLM_MODEL")
        if not self.model:
            raise ValueError(
                "No model configured. Set LITELLM_MODEL in .env "
                "or pass `model=` to the agent constructor."
            )
        self.tools: list[dict[str, Any]] = list(tools or [])
        self.tool_functions: dict[str, Callable[..., Any]] = {}
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds
        self.num_retries = num_retries
        self.usage = LLMUsage()

    # ------------------------------------------------------------ template
    async def execute(self, input_path: str, output_path: str) -> dict[str, Any]:
        """Run the agent: load ``input_path``, process, save to ``output_path``."""
        name = type(self).__name__
        logger.info("🤖 %s starting (model=%s)", name, self.model)

        context = await self._load_context(input_path)
        result = await self._process(context)
        await self._save_result(result, output_path)

        logger.info("✅ %s complete", name)
        return {
            "input_path": str(input_path),
            "output_path": str(output_path),
            "success": True,
            **self._result_metadata(result),
            "usage": self.usage.as_dict(),
        }

    @abstractmethod
    async def _load_context(self, input_path: str) -> dict[str, Any]:
        """Read the agent's input."""

    @abstractmethod
    async def _process(self, context: dict[str, Any]) -> dict[str, Any]:
        """Do the agent's work (usually calling the LLM)."""

    @abstractmethod
    async def _save_result(self, result: dict[str, Any], output_path: str) -> None:
        """Write the agent's output."""

    def _result_metadata(self, result: dict[str, Any]) -> dict[str, Any]:
        """Hook: extra fields to include in ``execute()``'s return value."""
        return {}

    # ------------------------------------------------------------ tools
    def register_tool_function(self, name: str, function: Callable[..., Any]) -> None:
        """Register the Python function backing an already-listed tool schema."""
        self.tool_functions[name] = function

    def register_tool(self, schema: dict[str, Any], function: Callable[..., Any]) -> None:
        """Add a tool schema and its implementation in one step."""
        self.tools.append(schema)
        self.register_tool_function(schema["function"]["name"], function)

    # ------------------------------------------------------------ plain LLM calls
    def _call_llm(self, prompt: str, system: str | None = None) -> str:
        """Single LLM call (blocking). Raises ``AgentLLMError`` on failure."""
        response = self._complete(self._build_messages(prompt, system))
        return response.choices[0].message.content or ""

    async def _acall_llm(self, prompt: str, system: str | None = None) -> str:
        """Single LLM call (non-blocking)."""
        response = await self._acomplete(self._build_messages(prompt, system))
        return response.choices[0].message.content or ""

    # ------------------------------------------------------------ tool-calling loop
    def _call_llm_with_tools(self, prompt: str, system: str | None = None) -> str:
        """LLM call that may use tools; loops until the model answers in text.

        Protocol: send prompt + tool schemas -> if the reply has ``tool_calls``,
        run each tool, append the assistant turn and one ``role="tool"`` turn per
        call, and ask again. Capped at ``MAX_TOOL_ROUNDS``.
        """
        messages = self._build_messages(prompt, system)
        for _ in range(self.MAX_TOOL_ROUNDS):
            message = self._complete(messages, tools=self.tools).choices[0].message
            if not getattr(message, "tool_calls", None):
                return message.content or ""
            messages.append(self._assistant_turn(message))
            for call in message.tool_calls:
                messages.append(self._tool_turn(call, self._run_tool_sync(call)))
        raise AgentLLMError(f"Tool-call loop exceeded {self.MAX_TOOL_ROUNDS} rounds")

    async def _acall_llm_with_tools(self, prompt: str, system: str | None = None) -> str:
        """Async version of ``_call_llm_with_tools``."""
        messages = self._build_messages(prompt, system)
        for _ in range(self.MAX_TOOL_ROUNDS):
            response = await self._acomplete(messages, tools=self.tools)
            message = response.choices[0].message
            if not getattr(message, "tool_calls", None):
                return message.content or ""
            messages.append(self._assistant_turn(message))
            for call in message.tool_calls:
                messages.append(self._tool_turn(call, await self._run_tool_async(call)))
        raise AgentLLMError(f"Tool-call loop exceeded {self.MAX_TOOL_ROUNDS} rounds")

    # ------------------------------------------------------------ internals
    @staticmethod
    def _build_messages(prompt: str, system: str | None) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return messages

    def _completion_kwargs(self, messages, tools) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "timeout": self.timeout_seconds,
            "num_retries": self.num_retries,
            "drop_params": True,  # silently drop params a provider doesn't support
        }
        if tools:
            kwargs["tools"] = tools
        return kwargs

    # Any: LiteLLM's return type also covers streaming, which these agents never use.
    def _complete(self, messages, tools=None) -> Any:
        try:
            response = litellm.completion(**self._completion_kwargs(messages, tools))
        except Exception as exc:  # litellm raises many provider-specific types
            raise AgentLLMError(f"LLM call failed ({self.model}): {exc}") from exc
        self._track_usage(response)
        return response

    async def _acomplete(self, messages, tools=None) -> Any:
        try:
            response = await litellm.acompletion(**self._completion_kwargs(messages, tools))
        except Exception as exc:
            raise AgentLLMError(f"LLM call failed ({self.model}): {exc}") from exc
        self._track_usage(response)
        return response

    def _track_usage(self, response) -> None:
        self.usage.llm_calls += 1
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.usage.prompt_tokens += getattr(usage, "prompt_tokens", 0) or 0
            self.usage.completion_tokens += getattr(usage, "completion_tokens", 0) or 0

    @staticmethod
    def _assistant_turn(message) -> dict[str, Any]:
        """Provider-neutral assistant message that echoes the tool calls."""
        return {
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments or "{}",
                    },
                }
                for call in message.tool_calls
            ],
        }

    @staticmethod
    def _tool_turn(call, result: dict[str, Any]) -> dict[str, Any]:
        return {
            "role": "tool",
            "tool_call_id": call.id,
            "name": call.function.name,
            "content": json.dumps(result, default=str),
        }

    def _prepare_tool(self, call) -> tuple[Callable[..., Any] | None, Any]:
        """Return (function, kwargs) or (None, error message)."""
        name = call.function.name
        function = self.tool_functions.get(name)
        if function is None:
            return None, f"unknown tool {name!r}"
        try:
            args = json.loads(call.function.arguments or "{}")
        except json.JSONDecodeError as exc:
            return None, f"invalid JSON arguments: {exc}"
        if not isinstance(args, dict):
            return None, "arguments must be a JSON object"
        return function, args

    def _run_tool_sync(self, call) -> dict[str, Any]:
        function, args = self._prepare_tool(call)
        if function is None:
            return self._tool_error(call, args)
        if inspect.iscoroutinefunction(function):
            return self._tool_error(
                call, "async tool used from a sync call; use _acall_llm_with_tools"
            )
        return self._invoke(call, function, args)

    async def _run_tool_async(self, call) -> dict[str, Any]:
        function, args = self._prepare_tool(call)
        if function is None:
            return self._tool_error(call, args)
        if inspect.iscoroutinefunction(function):
            try:
                result = await function(**args)
            except Exception as exc:  # noqa: BLE001 - report tool errors to the model
                return self._tool_error(call, f"{type(exc).__name__}: {exc}")
            return self._tool_ok(call, args, result)
        return self._invoke(call, function, args)

    def _invoke(self, call, function, args) -> dict[str, Any]:
        try:
            result = function(**args)
        except Exception as exc:  # noqa: BLE001 - report tool errors to the model
            return self._tool_error(call, f"{type(exc).__name__}: {exc}")
        return self._tool_ok(call, args, result)

    def _tool_ok(self, call, args, result) -> Any:
        self.usage.tool_calls += 1
        logger.info("🔧 Tool %s(%s) -> %s", call.function.name, args, str(result)[:200])
        return result

    def _tool_error(self, call, error: str) -> dict[str, Any]:
        """Errors go back to the model as data so it can recover, not crash the run."""
        self.usage.tool_calls += 1
        logger.warning("🔧 Tool %s failed: %s", call.function.name, error)
        return {"success": False, "error": error}
