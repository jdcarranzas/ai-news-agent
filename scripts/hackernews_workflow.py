"""Fetch HN stories and save them to markdown (updated for the M2 architecture).

Run from the repo root:  python -m scripts.hackernews_workflow
"""

import asyncio

from src.factories.fetcher_factory import FetcherFactory
from src.storage.markdown_storage import MarkdownStorage
from src.transformers.article_transformer import ArticleTransformer


async def main() -> None:
    fetcher = FetcherFactory.create("hackernews", ArticleTransformer(), MarkdownStorage(), limit=10)
    articles = await fetcher.fetch_and_save()
    print(f"✅ Done! Fetched and saved {len(articles)} articles")


if __name__ == "__main__":
    asyncio.run(main())
