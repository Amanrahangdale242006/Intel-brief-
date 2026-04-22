from __future__ import annotations

from datetime import date
from urllib.parse import parse_qsl, quote_plus, urlencode, urlparse, urlunparse

import feedparser
import requests
from newspaper import Article

from config import MAX_ARTICLES, NEWS_API_KEY, RSS_FEEDS


def fetch_from_newsapi(
    query: str,
    *,
    max_articles: int = MAX_ARTICLES,
    language: str = "en",
    sort_by: str = "relevancy",
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[dict]:
    if not NEWS_API_KEY:
        return []

    url = "https://newsapi.org/v2/everything"
    params: dict = {
        "q": query,
        "apiKey": NEWS_API_KEY,
        "pageSize": int(max_articles),
        "language": language,
        "sortBy": sort_by,
    }
    if from_date:
        params["from"] = from_date.isoformat()
    if to_date:
        params["to"] = to_date.isoformat()

    articles: list[dict] = []

    try:
        response = requests.get(url, params=params, timeout=20)
        data = response.json()

        for article in data.get("articles", []):
            source = (article.get("source") or {}).get("name") or "NewsAPI"
            articles.append(
                {
                    "title": article.get("title") or "",
                    "content": article.get("description") or "",
                    "url": article.get("url") or "",
                    "source": source,
                    "published_at": article.get("publishedAt") or "",
                }
            )

    except Exception as e:
        print("[ERROR NewsAPI]", e)

    return articles


def get_full_article(url: str) -> str:
    try:
        article = Article(url)
        article.download()
        article.parse()
        return article.text
    except:
        return ""


def _feed_source(feed_url: str, feed: feedparser.FeedParserDict) -> str:
    try:
        title = (feed.get("feed") or {}).get("title")
        if title:
            return str(title)
    except Exception:
        pass

    try:
        host = urlparse(feed_url).netloc
        return host.replace("www.", "") if host else "RSS"
    except Exception:
        return "RSS"


def clean_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return url

    try:
        parsed = urlparse(url)
        if not parsed.query:
            return url
        qs = parse_qsl(parsed.query, keep_blank_values=True)
        drop_prefixes = ("utm_", "at_", "fbclid", "gclid")
        cleaned = [(k, v) for (k, v) in qs if not any(k.startswith(p) for p in drop_prefixes)]
        new_query = urlencode(cleaned, doseq=True)
        return urlunparse(parsed._replace(query=new_query))
    except Exception:
        return url


def _google_entry_url(entry: feedparser.FeedParserDict) -> str:
    # Prefer the real publisher URL if provided by the RSS entry.
    try:
        src = entry.get("source") or {}
        href = src.get("href") or ""
        if href:
            return str(href)
    except Exception:
        pass

    # Sometimes the publisher URL is present as a `url=` query param.
    try:
        link = str(getattr(entry, "link", "") or "")
        parsed = urlparse(link)
        qs = dict(parse_qsl(parsed.query))
        if "url" in qs and qs["url"]:
            return str(qs["url"])
    except Exception:
        pass

    return str(getattr(entry, "link", "") or "")


def google_news_rss_url(query: str, *, language: str = "en", country: str = "IN") -> str:
    # Google News RSS is a reliable fallback for many publishers (including Hindi).
    # `ceid` format is `COUNTRY:LANG`.
    ceid = f"{country}:{language}"
    q = quote_plus(query.strip())
    return f"https://news.google.com/rss/search?q={q}&hl={language}&gl={country}&ceid={ceid}"


def fetch_from_rss(
    query: str,
    *,
    max_articles: int = MAX_ARTICLES,
    feed_urls: list[str] | tuple[str, ...] | None = None,
) -> list[dict]:
    query_l = query.lower().strip()
    articles: list[dict] = []

    try:
        urls = list(feed_urls) if feed_urls is not None else list(RSS_FEEDS)
        for feed_url in urls:
            feed = feedparser.parse(feed_url)
            source = _feed_source(feed_url, feed)
            is_google = "news.google.com/rss" in feed_url

            for entry in feed.entries:
                title = str(getattr(entry, "title", "") or "")
                summary = str(getattr(entry, "summary", "") or "")
                link = _google_entry_url(entry) if is_google else str(getattr(entry, "link", "") or "")
                link = clean_url(link)

                if (not is_google) and query_l and (query_l not in title.lower()) and (query_l not in summary.lower()):
                    continue

                # For Google feeds, once we have the publisher URL, we can extract like a normal feed.
                full_text = get_full_article(link) if link else ""

                entry_source = ""
                try:
                    entry_source = str(getattr(entry, "source", {}).get("title", "") or "")
                except Exception:
                    entry_source = ""

                articles.append(
                    {
                        "title": title,
                        "content": full_text if full_text else summary,
                        "url": link,
                        "source": entry_source or source,
                        "published_at": str(getattr(entry, "published", "") or ""),
                    }
                )
                if len(articles) >= int(max_articles):
                    return articles[: int(max_articles)]

    except Exception as e:
        print("[ERROR RSS]", e)

    return articles[: int(max_articles)]
