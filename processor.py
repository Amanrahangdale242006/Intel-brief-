from __future__ import annotations

import re

from utils.helpers import clean_text

_URL_RE = re.compile(r"https?://[^\s<>()]+")


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def remove_duplicates(articles: list[dict]) -> list[dict]:
    seen: set[str] = set()
    unique: list[dict] = []

    for article in articles:
        url = _norm(article.get("url", ""))
        title = _norm(article.get("title", ""))
        key = url or title
        if not key:
            continue

        if key in seen:
            continue

        seen.add(key)
        unique.append(article)

    return unique


def combine_articles(
    articles: list[dict],
    *,
    max_chars_per_article: int = 1500,
    include_urls: bool = False,
    strip_urls: bool = True,
) -> str:
    parts: list[str] = []

    for article in articles:
        title = (article.get("title") or "").strip()
        src = (article.get("source") or "").strip()
        url = (article.get("url") or "").strip()
        content = clean_text(article.get("content", "") or "")
        if strip_urls:
            content = re.sub(r"\bURL:\s*", "", content, flags=re.IGNORECASE)
            content = _URL_RE.sub("", content)
            content = re.sub(r"\s{2,}", " ", content).strip()
        if max_chars_per_article and len(content) > max_chars_per_article:
            content = content[:max_chars_per_article] + "…"

        header_lines: list[str] = []
        if title:
            header_lines.append(f"TITLE: {title}")
        if src:
            header_lines.append(f"SOURCE: {src}")
        if include_urls and url:
            header_lines.append(f"URL: {url}")

        header = "\n".join(header_lines).strip()
        if header:
            parts.append(header + "\n" + content)
        else:
            parts.append(content)

    return "\n\n".join(parts).strip() + "\n"
