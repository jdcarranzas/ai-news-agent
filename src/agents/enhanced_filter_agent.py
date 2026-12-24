"""News filter agent that can call tools while judging."""

from __future__ import annotations

from typing import Any

from src.agents.news_filter_agent import SYSTEM_PROMPT, NewsFilterAgent
from src.tools.calculator import CALCULATOR_SCHEMA, calculator
from src.tools.web_search import WEB_SEARCH_SCHEMA, web_search

TOOLS_PROMPT = """

You have tools available:
- calculator: for any arithmetic (growth percentages, comparisons of numbers in the article)
- web_search: to look up an unfamiliar company, product or term before judging
Use a tool only when it actually helps; most articles don't need one. If you used a tool, \
say so briefly in "reasoning". Your final answer must still be ONLY the JSON object."""


class EnhancedFilterAgent(NewsFilterAgent):
    """``NewsFilterAgent`` + calculator and (mock) web search via function calling.

    Only the *transport* of the prompt changes (tool loop instead of a single
    call); loading, parsing, thresholds and saving are inherited unchanged.
    """

    system_prompt = SYSTEM_PROMPT + TOOLS_PROMPT

    def __init__(self, model: str | None = None, *, max_concurrent: int = 3, **kwargs: Any) -> None:
        super().__init__(model=model, max_concurrent=max_concurrent, **kwargs)
        self.register_tool(CALCULATOR_SCHEMA, calculator)
        self.register_tool(WEB_SEARCH_SCHEMA, web_search)

    def _request_judgment(self, prompt: str) -> str:
        return self._call_llm_with_tools(prompt, system=self.system_prompt)

    async def _arequest_judgment(self, prompt: str) -> str:
        return await self._acall_llm_with_tools(prompt, system=self.system_prompt)
