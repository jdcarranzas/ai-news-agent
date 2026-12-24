"""Parse the GitHub Trending HTML page into plain records."""

from __future__ import annotations

import re
from typing import Any

from bs4 import BeautifulSoup, Tag

_INT_RE = re.compile(r"[\d,]+")


class GitHubTrendingParser:
    """Scrapes ``https://github.com/trending`` markup.

    Single Responsibility: HTML -> list of dict records. It knows nothing about
    HTTP or ``Article``; the records are handed to
    ``ArticleTransformer.transform_records``.
    """

    BASE_URL = "https://github.com"

    def parse(self, html: str, limit: int | None = None) -> list[dict[str, Any]]:
        soup = BeautifulSoup(html, "html.parser")
        records = [r for r in (self._parse_row(row) for row in soup.select("article.Box-row")) if r]
        return records[:limit] if limit is not None else records

    def _parse_row(self, row: Tag) -> dict[str, Any] | None:
        link = row.select_one("h2 a[href]")
        if link is None:
            return None
        href = link["href"].strip()
        name = href.strip("/")  # "owner/repo"
        stargazers = row.select_one(f'a[href="/{name}/stargazers"]')
        if name.count("/") != 1 or stargazers is None:
            return None  # sponsor blocks, ads or other non-repository rows

        description = self._text(row.select_one("p"))
        language = self._text(row.select_one('[itemprop="programmingLanguage"]'))
        total_stars = self._int(stargazers)
        stars_today = self._int(row.select_one("span.float-sm-right"))

        # Stats first so they survive the transformer's summary truncation.
        parts = [f"⭐ {total_stars:,} total"]
        if stars_today:
            parts.append(f"+{stars_today:,} today")
        parts += [p for p in (language, description) if p]
        summary = " · ".join(parts)

        return {
            "title": name,
            "url": f"{self.BASE_URL}/{name}",
            "summary": summary,
            "score": stars_today,
        }

    @staticmethod
    def _text(tag: Tag | None) -> str:
        return tag.get_text(" ", strip=True) if tag else ""

    @classmethod
    def _int(cls, tag: Tag | None) -> int:
        match = _INT_RE.search(cls._text(tag))
        return int(match.group().replace(",", "")) if match else 0
