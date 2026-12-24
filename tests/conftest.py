"""Shared pytest fixtures.

Unit tests never touch the internet: they spin up a tiny local aiohttp server
that imitates the Hacker News API and an RSS feed. Tests marked
``@pytest.mark.network`` hit the real APIs and are skipped automatically when
those hosts are unreachable.
"""

from __future__ import annotations

import os
import socket
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import pytest
import pytest_asyncio
from aiohttp import web
from aiohttp.test_utils import TestServer

NETWORK_HOSTS = [
    "https://hacker-news.firebaseio.com",
    "https://hnrss.org",
    "https://github.com",
]


def _reachable(url: str, timeout: float = 3.0) -> bool:
    host = urlparse(url).hostname
    try:
        with socket.create_connection((host, 443), timeout=timeout):
            return True
    except OSError:
        return False


def pytest_collection_modifyitems(config, items):
    _skip_llm_tests_without_credentials(items)
    if not any(item.get_closest_marker("network") for item in items):
        return
    if all(_reachable(u) for u in NETWORK_HOSTS):
        return
    skip = pytest.mark.skip(reason="network unavailable (HN / hnrss.org unreachable)")
    for item in items:
        if item.get_closest_marker("network"):
            item.add_marker(skip)


@pytest.fixture
def sample_article_kwargs() -> dict:
    """Minimal kwargs for constructing an Article in tests."""
    return {
        "title": "Sample article for tests",
        "url": "https://example.com/sample",
        "published_at": datetime(2026, 1, 1, 12, 0, 0),
        "source": "test",
    }


@pytest.fixture
def tmp_articles_dir(tmp_path):
    """A throwaway directory for MarkdownStorage output."""
    return tmp_path / "articles"


@pytest.fixture
def transformer():
    from src.transformers.article_transformer import ArticleTransformer

    return ArticleTransformer()


@pytest.fixture
def storage(tmp_articles_dir):
    from src.storage.markdown_storage import MarkdownStorage

    return MarkdownStorage(tmp_articles_dir)


# --------------------------------------------------------------------------- #
# Fake Hacker News API
# --------------------------------------------------------------------------- #
HN_ITEMS = {
    1: {
        "id": 1,
        "title": "Story one",
        "url": "https://one.example",
        "time": 1767268800,
        "score": 100,
    },
    2: {
        "id": 2,
        "title": "Story two",
        "url": "https://two.example",
        "time": 1767268800,
        "score": 50,
        "text": "x" * 500,
    },
    3: {"id": 3, "title": "Ask HN: no url", "time": 1767268800, "score": 10},  # skipped
    4: None,  # deleted item -> API returns null
    # 5 -> server returns 500
    6: {"id": 6, "title": "Story six", "url": "https://six.example", "time": 1767268800},
}
HN_TOP_IDS = [1, 2, 3, 4, 5, 6]

RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Fake feed</title><link>https://feed.example</link><description>d</description>
  <item>
    <title>RSS one</title><link>https://rss-one.example</link>
    <description>&lt;p&gt;Hello &amp;amp; &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</description>
    <pubDate>Thu, 01 Jan 2026 12:00:00 GMT</pubDate>
  </item>
  <item><title>RSS two (no date)</title><link>https://rss-two.example</link></item>
  <item><title>No link here</title></item>
  <item><link>https://no-title.example</link></item>
</channel></rss>
"""


def _build_app(delay: float = 0.0) -> web.Application:
    import asyncio

    async def topstories(_request):
        return web.json_response(HN_TOP_IDS)

    async def item(request):
        item_id = int(request.match_info["item_id"])
        if delay:
            await asyncio.sleep(delay)
        if item_id == 5:
            return web.Response(status=500, text="boom")
        return web.json_response(HN_ITEMS.get(item_id))

    async def feed(_request):
        return web.Response(text=RSS_XML, content_type="application/rss+xml")

    async def github_trending(_request):
        page = Path(__file__).parent / "fixtures" / "github_trending.html"
        return web.Response(text=page.read_text(encoding="utf-8"), content_type="text/html")

    async def broken_feed(_request):
        return web.Response(status=503, text="unavailable")

    app = web.Application()
    app.router.add_get("/v0/topstories.json", topstories)
    app.router.add_get("/v0/item/{item_id}.json", item)
    app.router.add_get("/feed.xml", feed)
    app.router.add_get("/broken.xml", broken_feed)
    app.router.add_get("/github/trending", github_trending)
    return app


@pytest_asyncio.fixture
async def fake_server():
    """Local HTTP server imitating HN + an RSS feed. Yields its base URL."""
    server = TestServer(_build_app())
    await server.start_server()
    try:
        yield str(server.make_url("")).rstrip("/")
    finally:
        await server.close()


@pytest_asyncio.fixture
async def slow_fake_server():
    """Same as ``fake_server`` but every HN item takes 0.2 s to respond."""
    server = TestServer(_build_app(delay=0.2))
    await server.start_server()
    try:
        yield str(server.make_url("")).rstrip("/")
    finally:
        await server.close()


# --------------------------------------------------------------------------- #
# LLM test doubles (Milestone 3)
# --------------------------------------------------------------------------- #
PROVIDER_KEYS = ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")


def _skip_llm_tests_without_credentials(items):
    from dotenv import load_dotenv

    load_dotenv()
    configured = os.getenv("LITELLM_MODEL") and any(os.getenv(k) for k in PROVIDER_KEYS)
    if configured:
        return
    skip = pytest.mark.skip(reason="LITELLM_MODEL / provider API key not configured")
    for item in items:
        if item.get_closest_marker("llm"):
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def _block_real_llm_calls(request, monkeypatch):
    """Unit tests must never spend API credits: real calls only in @pytest.mark.llm."""
    if request.node.get_closest_marker("llm"):
        return
    import litellm

    def refuse(*_args, **_kwargs):
        raise AssertionError("Real LLM call in a unit test — use the fake_llm fixture")

    async def arefuse(*_args, **_kwargs):
        refuse()

    monkeypatch.setattr(litellm, "completion", refuse)
    monkeypatch.setattr(litellm, "acompletion", arefuse)
    monkeypatch.setenv("LITELLM_MODEL", "fake/test-model")


def make_tool_call(name: str, arguments: str | dict, call_id: str = "call_1"):
    import json as _json
    from types import SimpleNamespace

    if isinstance(arguments, dict):
        arguments = _json.dumps(arguments)
    return SimpleNamespace(
        id=call_id, type="function", function=SimpleNamespace(name=name, arguments=arguments)
    )


def make_response(
    content: str | None = None, tool_calls=None, prompt_tokens=10, completion_tokens=5
):
    """Minimal object shaped like a LiteLLM ModelResponse."""
    from types import SimpleNamespace

    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=message)],
        usage=SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=completion_tokens),
    )


class FakeLLM:
    """Scripted stand-in for litellm.completion / acompletion.

    ``replies`` is either a list (returned in order) or a callable receiving
    the call kwargs. A reply can be a string (-> text response), a response
    object, or an Exception (raised).
    """

    def __init__(self, replies, delay: float = 0.0):
        self._replies = replies
        self._index = 0
        self.delay = delay
        self.calls: list[dict] = []

    def _next(self, kwargs):
        self.calls.append(kwargs)
        if callable(self._replies):
            reply = self._replies(kwargs)
        else:
            reply = self._replies[min(self._index, len(self._replies) - 1)]
            self._index += 1
        if isinstance(reply, Exception):
            raise reply
        return make_response(reply) if isinstance(reply, str) else reply

    def completion(self, **kwargs):
        return self._next(kwargs)

    async def acompletion(self, **kwargs):
        import asyncio

        if self.delay:
            await asyncio.sleep(self.delay)
        return self._next(kwargs)


@pytest.fixture
def fake_llm(monkeypatch):
    """``fake = fake_llm([...])`` patches LiteLLM and returns the FakeLLM."""
    import litellm

    def install(replies, delay: float = 0.0) -> FakeLLM:
        fake = FakeLLM(replies, delay=delay)
        monkeypatch.setattr(litellm, "completion", fake.completion)
        monkeypatch.setattr(litellm, "acompletion", fake.acompletion)
        return fake

    return install
