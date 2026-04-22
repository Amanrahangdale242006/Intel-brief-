import os
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=ENV_FILE)


def _clean_env(name: str) -> str | None:
    value = os.getenv(name)
    if value is None:
        return None
    value = value.strip().strip("\"'")
    return value or None


NEWS_API_KEY = _clean_env("NEWS_API_KEY")
OPENAI_API_KEY = _clean_env("OPENAI_API_KEY")

MAX_ARTICLES = 10
SUMMARY_POINTS = 7

RSS_FEEDS_EN = [
    # India
    "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms",
    "https://www.thehindu.com/news/national/feeder/default.rss",
    "https://indianexpress.com/feed/",

    # International
    "http://feeds.bbci.co.uk/news/rss.xml",
    "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
    "https://feeds.reuters.com/reuters/topNews",
    "https://www.aljazeera.com/xml/rss/all.xml",
]

# Hindi sources (RSS where available). If a feed is down, Google News RSS still provides Hindi coverage.
RSS_FEEDS_HI = [
    "https://feeds.bbci.co.uk/hindi/rss.xml",
]

# Backwards compatible default.
RSS_FEEDS = RSS_FEEDS_EN
