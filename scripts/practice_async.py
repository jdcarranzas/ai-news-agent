"""Milestone 1 / Evening 2 / Step 1 — async warm-up.

Run:  python scripts/practice_async.py
"""

import asyncio

import aiohttp


async def fetch_example() -> dict:
    url = "https://api.github.com/repos/python/cpython"
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            data = await response.json()
            print(f"✅ Fetched: {data['name']}")
            return data


if __name__ == "__main__":
    asyncio.run(fetch_example())
