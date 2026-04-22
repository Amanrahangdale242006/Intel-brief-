from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache

from transformers import pipeline

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


@lru_cache(maxsize=2)
def _summarizer():
    return pipeline("summarization", model="sshleifer/distilbart-cnn-12-6")


@lru_cache(maxsize=2)
def _sentiment():
    return pipeline("sentiment-analysis", model="distilbert-base-uncased-finetuned-sst-2-english")


def _extractive_summary(text: str, points: int) -> str:
    text = (text or "").strip()
    if not text:
        return ""

    sentences = [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]
    if not sentences:
        return text[:600]

    words = re.findall(r"[A-Za-z][A-Za-z']+", text.lower())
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
        "say",
        "says",
    }
    freq = Counter([w for w in words if len(w) > 3 and w not in stop])
    if not freq:
        picked = sentences[:points]
        return "\n".join([f"{i+1}. {s}" for i, s in enumerate(picked)])

    scored: list[tuple[int, float]] = []
    for i, s in enumerate(sentences):
        sw = re.findall(r"[A-Za-z][A-Za-z']+", s.lower())
        score = sum(freq.get(w, 0) for w in sw) / (1 + math.sqrt(len(sw) or 1))
        scored.append((i, score))

    top_idx = [i for i, _ in sorted(scored, key=lambda x: x[1], reverse=True)[: max(1, points)]]
    top_idx.sort()
    picked = [sentences[i] for i in top_idx][:points]
    return "\n".join([f"{i+1}. {s}" for i, s in enumerate(picked)]).strip()


def _to_bullets(text: str, points: int) -> str:
    sentences = [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]
    if not sentences:
        return text.strip()

    picked = sentences[: max(1, points)]
    compact = []
    for s in picked:
        if len(s) > 220:
            s = s[:220].rstrip() + "…"
        compact.append(s)
    return "\n".join([f"{i+1}. {s}" for i, s in enumerate(compact)]).strip()


def summarize(text: str, topic: str, *, points: int = 7) -> str:
    text = (text or "").strip()
    topic = (topic or "").strip()
    if not text:
        return "No content available."

    points = int(points) if points else 7
    points = max(3, min(points, 12))

    # Keep inputs bounded so models don't choke on extremely long pages.
    text = text[:9000]

    try:
        summarizer = _summarizer()
        chunks = []
        chunk_size = 1800
        for i in range(0, len(text), chunk_size):
            chunk = text[i : i + chunk_size].strip()
            if chunk:
                chunks.append(chunk)
            if len(chunks) >= 6:
                break

        partials = []
        for chunk in chunks:
            out = summarizer(chunk, max_length=140, min_length=40, do_sample=False)
            partials.append(out[0]["summary_text"])

        combined = " ".join(partials).strip()
        if not combined:
            raise RuntimeError("Empty model summary")

        headline = f"{topic}: " if topic else ""
        return headline + _to_bullets(combined, points)

    except Exception:
        extracted = _extractive_summary(text, points)
        headline = f"{topic}: " if topic else ""
        return (headline + extracted).strip()


def sentiment_score(text: str) -> dict:
    text = (text or "").strip()
    if not text:
        return {"label": "NEUTRAL", "score": 0.0}

    try:
        model = _sentiment()
        out = model(text[:1200])[0]
        return {"label": out.get("label", "UNKNOWN"), "score": float(out.get("score", 0.0))}
    except Exception as e:
        return {"label": "ERROR", "score": 0.0, "error": str(e)}
