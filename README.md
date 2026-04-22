## IntelBrief (Streamlit)

Multi-source news briefing app with a modern Streamlit UI.

### Features
- NewsAPI + RSS fetching (toggle sources)
- Deduping + clean summarization (Transformers)
- Hindi: Google News RSS fallback + BBC Hindi RSS
- Date range + sorting for NewsAPI
- Exports: TXT / Markdown / CSV
- Insights: source breakdown + keyword signals (+ optional sentiment)
- Local history saved to `news_brief/data/history.jsonl`

### Setup
1. Install dependencies:
   - `pip install -r news_brief/requirements.txt`
2. Add your NewsAPI key:
   - Copy `news_brief/.env.example` → `news_brief/.env`
   - Set `NEWS_API_KEY=...`

### Run
- `streamlit run news_brief/app.py`

### Notes
- First run will download HuggingFace models (summarization / sentiment). This can take a few minutes.
- If you don’t want sentiment, keep **Extras → Sentiment** unchecked.
