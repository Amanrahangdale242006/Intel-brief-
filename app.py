# -*- coding: utf-8 -*-

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import streamlit as st

from fetcher import fetch_from_newsapi, fetch_from_rss, google_news_rss_url
from processor import combine_articles, remove_duplicates
from summarizer import summarize
from config import NEWS_API_KEY
from config import RSS_FEEDS_EN, RSS_FEEDS_HI

APP_TITLE = "IntelBrief"
DATA_DIR = Path(__file__).parent / "data"
HISTORY_FILE = DATA_DIR / "history.jsonl"

_URL_RE = re.compile(r"https?://[^\s<>()]+")
_NUM_BULLET_RE = re.compile(r"\b\d{1,2}\.\s+")

_NEWSAPI_LANGS: dict[str, str] = {
    "ar": "Arabic",
    "de": "German",
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "he": "Hebrew",
    "it": "Italian",
    "nl": "Dutch",
    "no": "Norwegian",
    "pt": "Portuguese",
    "ru": "Russian",
    "sv": "Swedish",
    "ud": "Urdu",
    "zh": "Chinese",
}

_EXTRA_LANGS: dict[str, str] = {
    "hi": "Hindi (RSS/Google)",
}

_HI_PUBLISHERS: dict[str, str] = {
    "Dainik Jagran": "jagran.com",
    "Amar Ujala": "amarujala.com",
    "Dainik Bhaskar": "bhaskar.com",
    "Aaj Tak": "aajtak.in",
    "Live Hindustan": "livehindustan.com",
    "Navbharat Times": "navbharattimes.indiatimes.com",
}


def _inject_css() -> None:
    st.markdown(
        """
<style>
:root {
  --bg0: #020617;
  --bg1: #0b1220;
  --panel: rgba(30, 41, 59, 0.55);
  --panel2: rgba(15, 23, 42, 0.55);
  --text: #e2e8f0;
  --muted: #94a3b8;
  --accent1: #3b82f6;
  --accent2: #8b5cf6;
}

html, body, [class*="css"] {
  background: radial-gradient(1200px 600px at 10% 0%, rgba(59, 130, 246, 0.18), transparent 50%),
              radial-gradient(1000px 500px at 90% 10%, rgba(139, 92, 246, 0.16), transparent 45%),
              linear-gradient(160deg, var(--bg1), var(--bg0));
  color: var(--text);
}

h1, h2, h3 { letter-spacing: -0.02em; }

.hero-title {
  font-size: 3rem;
  font-weight: 780;
  line-height: 1.05;
  margin-bottom: 0.2rem;
  background: linear-gradient(90deg, var(--accent1), var(--accent2));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}
.hero-subtitle { color: var(--muted); margin-top: 0.15rem; }

.glass {
  background: var(--panel);
  border: 1px solid rgba(148, 163, 184, 0.18);
  border-radius: 18px;
  padding: 18px 18px;
  backdrop-filter: blur(12px);
  box-shadow: 0 18px 60px rgba(0, 0, 0, 0.35);
}

.brief-card {
  overflow-wrap: anywhere;
  word-break: break-word;
  max-height: 520px;
  overflow: auto;
}
.brief-list {
  margin: 0;
  padding-left: 1.25rem;
}
.brief-list li {
  margin: 0.35rem 0 0.75rem 0;
  line-height: 1.55;
}
.brief-card a {
  color: #93c5fd;
  text-decoration: none;
  word-break: break-all;
}
.brief-card a:hover { text-decoration: underline; }
.pill {
  display: inline-block;
  padding: 0.25rem 0.6rem;
  border-radius: 999px;
  border: 1px solid rgba(148, 163, 184, 0.22);
  color: var(--muted);
  font-size: 0.8rem;
  margin-right: 0.35rem;
  margin-top: 0.25rem;
}

.stButton > button {
  border-radius: 12px;
  background: linear-gradient(90deg, var(--accent2), var(--accent1));
  color: white;
  font-weight: 700;
  padding: 0.6rem 1rem;
  border: none;
}

section[data-testid="stSidebar"] {
  background: rgba(2, 6, 23, 0.92);
  border-right: 1px solid rgba(148, 163, 184, 0.14);
}

::-webkit-scrollbar { width: 9px; }
::-webkit-scrollbar-thumb {
  background: rgba(59, 130, 246, 0.75);
  border-radius: 999px;
}
</style>
        """,
        unsafe_allow_html=True,
    )


def _domain(url: str) -> str:
    try:
        host = urlparse(url).netloc
        return host.replace("www.", "") if host else "unknown"
    except Exception:
        return "unknown"


def _load_history() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []

    items: list[dict] = []
    for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            items.append(json.loads(line))
        except Exception:
            continue
    return items


def _append_history(item: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with HISTORY_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


@st.cache_data(show_spinner=False)
def _fetch_news_cached(
    topic: str,
    include_newsapi: bool,
    include_rss: bool,
    max_articles: int,
    language: str,
    sort_by: str,
    from_date: date | None,
    to_date: date | None,
    rss_feed_urls: tuple[str, ...],
) -> list[dict]:
    articles: list[dict] = []
    if include_newsapi:
        articles.extend(
            fetch_from_newsapi(
                topic,
                max_articles=max_articles,
                language=language,
                sort_by=sort_by,
                from_date=from_date,
                to_date=to_date,
            )
        )
    if include_rss:
        articles.extend(fetch_from_rss(topic, max_articles=max_articles, feed_urls=rss_feed_urls))
    return articles


def _build_export_markdown(topic: str, summary: str, articles: list[dict]) -> str:
    lines = [f"# {topic} — News Brief", ""]
    lines.append("## Summary")
    lines.append("")
    lines.append(summary.strip())
    lines.append("")
    lines.append("## Articles")
    lines.append("")
    for idx, a in enumerate(articles, 1):
        src = a.get("source") or _domain(a.get("url", ""))
        url = a.get("url", "")
        title = (a.get("title") or "").strip() or f"Article {idx}"
        lines.append(f"{idx}. [{title}]({url}) — _{src}_")
    lines.append("")
    return "\n".join(lines)


def _strip_topic_prefix(summary: str, topic: str) -> str:
    summary = (summary or "").strip()
    topic = (topic or "").strip()
    if not summary or not topic:
        return summary

    if summary.lower().startswith(topic.lower() + ":"):
        return summary[len(topic) + 1 :].lstrip()
    return summary


def _remove_urls(text: str) -> str:
    text = re.sub(r"\bURL:\s*", "", text, flags=re.IGNORECASE)
    text = _URL_RE.sub("", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def _parse_numbered_bullets(text: str) -> list[str]:
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    # Case 1: already line-broken numbered bullets.
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    numbered_lines = []
    for ln in lines:
        if re.match(r"^\d{1,2}\.\s+", ln):
            numbered_lines.append(re.sub(r"^\d{1,2}\.\s+", "", ln).strip())
    if len(numbered_lines) >= 2:
        return numbered_lines

    # Case 2: numbered bullets embedded in one long paragraph.
    matches = list(_NUM_BULLET_RE.finditer(text))
    if len(matches) >= 2:
        items: list[str] = []
        for i, m in enumerate(matches):
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            chunk = text[start:end].strip()
            if chunk:
                items.append(chunk)
        if items:
            return items

    # Fallback: treat as a single item.
    return [text]


def _linkify_raw(text: str) -> str:
    parts: list[str] = []
    last = 0

    for match in _URL_RE.finditer(text):
        parts.append(html.escape(text[last : match.start()]).replace("\n", "<br>"))
        url = match.group(0)
        safe_href = html.escape(url, quote=True)
        safe_label = html.escape(url)
        parts.append(f'<a href="{safe_href}" target="_blank" rel="noopener noreferrer">{safe_label}</a>')
        last = match.end()

    parts.append(html.escape(text[last:]).replace("\n", "<br>"))
    return "".join(parts)


def _format_brief_html(summary: str, topic: str, *, hide_urls: bool) -> str:
    summary = _strip_topic_prefix(summary, topic)
    if hide_urls:
        summary = _remove_urls(summary)

    items = _parse_numbered_bullets(summary)
    if not items:
        return "<div>(No summary generated.)</div>"

    li_parts: list[str] = []
    for item in items:
        item = item.strip()
        if not item:
            continue
        if hide_urls:
            li_parts.append(f"<li>{html.escape(item).replace(chr(10), '<br>')}</li>")
        else:
            li_parts.append(f"<li>{_linkify_raw(item)}</li>")

    if not li_parts:
        return "<div>(No summary generated.)</div>"

    return '<ol class="brief-list">' + "".join(li_parts) + "</ol>"


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="🧠", layout="wide", initial_sidebar_state="expanded")
    _inject_css()

    st.markdown(f'<div class="hero-title">🧠 {APP_TITLE}</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="hero-subtitle">An LLM-based model for news briefing with modern UX.</div>',
        unsafe_allow_html=True,
    )

    # -------- Sidebar controls -------- #
    st.sidebar.header("Control Panel")
    topic = st.sidebar.text_input("Topic", "Artificial Intelligence")

    col_a, col_b = st.sidebar.columns(2)
    include_newsapi = col_a.checkbox("NewsAPI", True)
    include_rss = col_b.checkbox("RSS", True)
    if include_newsapi and not NEWS_API_KEY:
        st.sidebar.warning("`NEWS_API_KEY` not set — NewsAPI results will be empty.")

    max_articles = st.sidebar.slider("Max articles (per source)", 5, 30, 10)
    summary_points = st.sidebar.slider("Summary points", 3, 12, 7)

    lang_options = {**_NEWSAPI_LANGS, **_EXTRA_LANGS}
    lang_codes = list(lang_options.keys())
    default_lang_index = lang_codes.index("en") if "en" in lang_codes else 0
    language = st.sidebar.selectbox(
        "Language",
        lang_codes,
        index=default_lang_index,
        format_func=lambda c: f"{lang_options.get(c, c)} ({c})",
    )
    newsapi_supported = (language in _NEWSAPI_LANGS) and bool(NEWS_API_KEY)
    newsapi_effective = include_newsapi and newsapi_supported
    if include_newsapi and (language not in _NEWSAPI_LANGS):
        st.sidebar.info("NewsAPI doesn’t support this language; RSS/Google will be used.")
    if include_newsapi and (not NEWS_API_KEY):
        st.sidebar.info("Set `NEWS_API_KEY` to enable NewsAPI.")

    sort_by = st.sidebar.selectbox(
        "Sort by (NewsAPI)",
        ["relevancy", "publishedAt", "popularity"],
        index=0,
        disabled=not newsapi_effective,
    )

    with st.sidebar.expander("Date range (NewsAPI)", expanded=False):
        use_dates = st.checkbox("Limit by date", False, key="use_dates", disabled=not newsapi_effective)
        default_from = date.today() - timedelta(days=7)
        from_date = st.date_input("From", default_from, disabled=not newsapi_effective or not use_dates)
        to_date = st.date_input("To", date.today(), disabled=not newsapi_effective or not use_dates)

    enable_cache = st.sidebar.checkbox("Enable cache", True)
    show_raw = st.sidebar.checkbox("Show raw content", False)

    with st.sidebar.expander("Extras", expanded=False):
        enable_sentiment = st.checkbox("Sentiment (slow, optional)", False, key="enable_sentiment")
        save_to_history = st.checkbox("Save to history", True, key="save_to_history")
        if st.button("Clear cache"):
            st.cache_data.clear()
            st.success("Cache cleared.")

    generate = st.sidebar.button("Generate brief", type="primary")

    if "history" not in st.session_state:
        st.session_state["history"] = _load_history()

    # -------- Main flow -------- #
    if not generate:
        st.markdown(
            """
<div class="glass">
  <div style="font-size: 1.05rem; font-weight: 650;">Quick tips</div>
  <div style="color: var(--muted); margin-top: 0.35rem;">
    Use <b>NewsAPI</b> for breadth and <b>RSS</b> for fast headlines. Toggle date range for fresher briefs.
  </div>
  <div style="margin-top: 0.65rem;">
    <span class="pill">Source breakdown</span>
    <span class="pill">Keyword insights</span>
    <span class="pill">Export to TXT/MD</span>
    <span class="pill">Brief history</span>
  </div>
</div>
            """,
            unsafe_allow_html=True,
        )
        st.stop()

    if not topic.strip():
        st.error("Enter a valid topic.")
        st.stop()

    if not include_newsapi and not include_rss:
        st.error("Select at least one source (NewsAPI or RSS).")
        st.stop()

    from_dt = from_date if (newsapi_effective and use_dates) else None
    to_dt = to_date if (newsapi_effective and use_dates) else None
    if from_dt and to_dt and from_dt > to_dt:
        st.error("Invalid date range: 'From' must be on/before 'To'.")
        st.stop()

    rss_feeds = RSS_FEEDS_HI if language == "hi" else RSS_FEEDS_EN
    # Always include Google News RSS as a reliable fallback; for Hindi it brings in many Hindi publishers.
    rss_lang = "hi" if language == "hi" else "en"
    google_rss = google_news_rss_url(topic.strip(), language=rss_lang, country="IN")

    if language == "hi" and include_rss:
        selected_publishers = st.sidebar.multiselect(
            "Hindi publishers (optional boost)",
            list(_HI_PUBLISHERS.keys()),
            default=["Dainik Jagran", "Amar Ujala", "Aaj Tak"],
            help="Adds extra Google News RSS queries constrained to these publishers.",
        )
        publisher_feeds = [
            google_news_rss_url(f"{topic.strip()} site:{_HI_PUBLISHERS[name]}", language="hi", country="IN")
            for name in selected_publishers
            if name in _HI_PUBLISHERS
        ]
        rss_feed_urls = tuple([google_rss, *publisher_feeds, *rss_feeds])
    else:
        rss_feed_urls = tuple([google_rss, *rss_feeds])

    with st.spinner("Fetching news…"):
        if enable_cache:
            all_articles = _fetch_news_cached(
                topic.strip(),
                include_newsapi=newsapi_effective,
                include_rss=include_rss,
                max_articles=max_articles,
                language=language if (language in _NEWSAPI_LANGS) else "en",
                sort_by=sort_by,
                from_date=from_dt,
                to_date=to_dt,
                rss_feed_urls=rss_feed_urls,
            )
        else:
            all_articles = []
            if newsapi_effective:
                all_articles.extend(
                    fetch_from_newsapi(
                        topic.strip(),
                        max_articles=max_articles,
                        language=language,
                        sort_by=sort_by,
                        from_date=from_dt,
                        to_date=to_dt,
                    )
                )
            if include_rss:
                all_articles.extend(fetch_from_rss(topic.strip(), max_articles=max_articles, feed_urls=rss_feed_urls))

    if not all_articles:
        st.warning("No news found. Try broader keywords or remove date limits.")
        st.stop()

    with st.spinner("Cleaning & deduplicating…"):
        unique_articles = remove_duplicates(all_articles)
        combined_text = combine_articles(unique_articles)

    with st.spinner("Generating summary…"):
        summary = summarize(combined_text, topic.strip(), points=summary_points)

    generated_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    sources = [(a.get("source") or _domain(a.get("url", ""))) for a in unique_articles]
    src_counts = pd.Series(sources).value_counts()

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Fetched", len(all_articles))
    col2.metric("Unique", len(unique_articles))
    col3.metric("Sources", int(src_counts.shape[0]))
    col4.metric("Summary points", summary_points)

    tab_brief, tab_articles, tab_insights, tab_history = st.tabs(["Brief", "Articles", "Insights", "History"])

    with tab_brief:
        st.markdown("### News brief")
        hide_urls_in_brief = st.checkbox(
            "Hide URLs in brief",
            True,
            key="hide_urls_in_brief",
            help="Keeps the brief readable. Full links remain in the Articles tab.",
        )
        brief_html = _format_brief_html(summary, topic.strip(), hide_urls=hide_urls_in_brief)
        st.markdown(f'<div class="glass brief-card">{brief_html}</div>', unsafe_allow_html=True)

        export_txt = summary
        export_md = _build_export_markdown(topic.strip(), summary, unique_articles)
        export_csv = (
            pd.DataFrame(unique_articles)
            .reindex(columns=["title", "source", "published_at", "url", "content"])
            .to_csv(index=False)
        )

        dl1, dl2, dl3 = st.columns(3)
        dl1.download_button("Download TXT", data=export_txt, file_name=f"{topic.strip().replace(' ', '_')}_brief.txt")
        dl2.download_button("Download Markdown", data=export_md, file_name=f"{topic.strip().replace(' ', '_')}_brief.md")
        dl3.download_button("Download CSV", data=export_csv, file_name=f"{topic.strip().replace(' ', '_')}_articles.csv")

        st.markdown("#### Copy-friendly")
        st.text_area("Summary", export_txt, height=180)

    with tab_articles:
        st.markdown("### Source articles")
        search_filter = st.text_input("Filter by title", "")

        for idx, article in enumerate(unique_articles, 1):
            title = (article.get("title") or "").strip()
            if search_filter and search_filter.lower() not in title.lower():
                continue

            src = article.get("source") or _domain(article.get("url", ""))
            url = article.get("url", "")
            published_at = (article.get("published_at") or "").strip()
            content = article.get("content", "") or ""
            snippet = content if show_raw else (content[:600] + ("…" if len(content) > 600 else ""))

            with st.expander(f"{idx}. {title}", expanded=False):
                meta_cols = st.columns([2, 2, 3])
                meta_cols[0].markdown(f"**Source:** {src}")
                meta_cols[1].markdown(f"**Published:** {published_at or '—'}")
                meta_cols[2].markdown(f"**Link:** [open]({url})" if url else "**Link:** (missing)")
                st.caption(f"Domain: {_domain(url)}")
                st.write(snippet if snippet else "(No extracted content)")

    with tab_insights:
        st.markdown("### Insights")

        left, right = st.columns([2, 3])
        with left:
            st.markdown("#### Source breakdown")
            st.bar_chart(src_counts)

        with right:
            st.markdown("#### Keyword signals")
            text_blob = " ".join([(a.get("title") or "") + " " + (a.get("content") or "") for a in unique_articles])
            words = pd.Series([w.lower().strip(".,:;!?()[]{}\\\"'") for w in text_blob.split()])
            stop = {
                "the",
                "a",
                "an",
                "and",
                "or",
                "to",
                "of",
                "in",
                "on",
                "for",
                "with",
                "at",
                "by",
                "from",
                "as",
                "is",
                "are",
                "was",
                "were",
                "be",
                "been",
                "it",
                "this",
                "that",
                "these",
                "those",
                "their",
                "they",
                "you",
                "your",
                "we",
                "our",
                "i",
                "he",
                "she",
                "them",
                "his",
                "her",
                "not",
                "but",
                "will",
                "would",
                "can",
                "could",
                "should",
                "may",
                "might",
                "also",
                "more",
                "most",
                "about",
                "into",
                "over",
                "after",
                "before",
                "than",
                "then",
                "new",
                "news",
                "says",
                "say",
            }
            filtered = words[(words.str.len() >= 4) & (~words.isin(stop))]
            top = filtered.value_counts().head(18)
            st.bar_chart(top)

        if enable_sentiment:
            from summarizer import sentiment_score  # optional model load

            st.markdown("#### Sentiment (optional)")
            scores = []
            for a in unique_articles[: min(len(unique_articles), 15)]:
                scores.append(sentiment_score((a.get("title") or "") + "\n" + (a.get("content") or "")))
            if scores:
                st.dataframe(pd.DataFrame(scores), use_container_width=True)
            else:
                st.info("No sentiment results available.")

        st.caption("Tip: Sentiment uses a transformer model and may take time on first run.")

    with tab_history:
        st.markdown("### History")

        if save_to_history:
            item = {
                "topic": topic.strip(),
                "generated_at": generated_at,
                "sources": dict(src_counts.to_dict()),
                "summary_points": summary_points,
                "unique_articles": len(unique_articles),
                "summary": summary,
            }
            _append_history(item)
            st.session_state["history"] = [item] + st.session_state["history"]

        history = st.session_state.get("history", [])
        if not history:
            st.info("No saved briefs yet.")
        else:
            for i, item in enumerate(history[:20], 1):
                when = item.get("generated_at", "")
                t = item.get("topic", "")
                with st.expander(f"{i}. {t} — {when}", expanded=False):
                    st.write(item.get("summary", ""))
                    st.download_button(
                        "Download TXT",
                        data=item.get("summary", ""),
                        file_name=f"{t.replace(' ', '_')}_brief_{when.replace(':', '-')}.txt",
                        key=f"hist_dl_{i}",
                    )

    st.markdown("---")
    st.caption("Built with Streamlit • Multi-source news briefs with modern UX")


if __name__ == "__main__":
    main()
