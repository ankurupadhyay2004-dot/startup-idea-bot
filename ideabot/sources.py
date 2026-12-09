"""Free trend sources: RSS feeds, Google Trends, Google News, Reddit, Hacker News.

Every fetcher returns a list of "signals":
    {id, source, title, url, summary, published}
A failing source never stops the run; its error is reported instead.
"""

import calendar
import datetime as dt
import hashlib
import html
import re
import time
import urllib.parse

import feedparser
import requests

USER_AGENT = "Mozilla/5.0 (compatible; startup-idea-bot/1.0; +https://github.com/)"
TIMEOUT = 25


def _get(url):
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    resp.raise_for_status()
    return resp


def clean_text(text, limit=280):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def make_signal(source, title, url, summary="", published=None):
    key = (url or title or "").strip().lower()
    return {
        "id": hashlib.sha1(key.encode("utf-8")).hexdigest()[:12],
        "source": source,
        "title": clean_text(title, 200),
        "url": url or "",
        "summary": clean_text(summary),
        "published": published or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def _entry_time(entry):
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return dt.datetime.fromtimestamp(calendar.timegm(t), dt.timezone.utc).isoformat(timespec="seconds")
    return None


def fetch_rss(name, url, limit):
    feed = feedparser.parse(_get(url).content)
    out = []
    for e in feed.entries[:limit]:
        title = e.get("title", "")
        if not title:
            continue
        summary = e.get("summary", "") or e.get("description", "")
        # Google Trends puts traffic numbers in a custom tag
        traffic = e.get("ht_approx_traffic")
        if traffic:
            summary = f"Search volume about {traffic}. {summary}"
        out.append(make_signal(name, title, e.get("link", ""), summary, _entry_time(e)))
    return out


def fetch_google_news(query, lang, limit):
    lang = "hi" if lang == "hi" else "en"
    params = {
        "q": f"{query} when:7d",
        "hl": "hi" if lang == "hi" else "en-IN",
        "gl": "IN",
        "ceid": f"IN:{lang}",
    }
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(params)
    return fetch_rss(f"Google News: {query}", url, limit)


def fetch_reddit(sub, limit):
    url = f"https://www.reddit.com/r/{sub}/top/.rss?t=week"
    return fetch_rss(f"Reddit r/{sub}", url, limit)


def fetch_hackernews(limit):
    week_ago = int(time.time()) - 7 * 24 * 3600
    queries = [
        ("Hacker News front page", "https://hn.algolia.com/api/v1/search?tags=front_page"),
        (
            "Show HN",
            "https://hn.algolia.com/api/v1/search?tags=show_hn"
            f"&numericFilters=created_at_i>{week_ago},points>40",
        ),
    ]
    out = []
    for name, url in queries:
        hits = _get(url).json().get("hits", [])[:limit]
        for h in hits:
            title = h.get("title") or h.get("story_title")
            if not title:
                continue
            link = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
            summary = f"{h.get('points', 0)} points, {h.get('num_comments', 0)} comments on Hacker News."
            out.append(make_signal(name, title, link, summary, h.get("created_at")))
    return out


def collect_all(cfg, log=print):
    """Run every configured source. Returns (signals, errors)."""
    src = cfg.get("sources", {})
    limit = int(cfg["collection"]["max_signals_per_source"])
    jobs = []
    for feed in src.get("rss", []) or []:
        jobs.append((feed["name"], lambda f=feed: fetch_rss(f["name"], f["url"], limit)))
    for q in src.get("google_news", []) or []:
        jobs.append((f"Google News: {q['query']}", lambda q=q: fetch_google_news(q["query"], q.get("lang", "en"), limit)))
    for sub in src.get("reddit", []) or []:
        jobs.append((f"Reddit r/{sub}", lambda s=sub: fetch_reddit(s, limit)))
    if src.get("hackernews"):
        jobs.append(("Hacker News", lambda: fetch_hackernews(limit)))

    signals, errors = [], []
    for name, job in jobs:
        try:
            got = job()
            signals.extend(got)
            log(f"  ✓ {name}: {len(got)}")
        except Exception as exc:  # one bad source must not stop the run
            errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:160]}")
            log(f"  ✗ {name}: {type(exc).__name__}")
        time.sleep(1)  # be polite to free services
    return signals, errors


def find_related(keywords, limit=5):
    """Search Google News for coverage related to an idea (possible competitors)."""
    out, seen = [], set()
    for kw in keywords[:2]:
        try:
            for s in fetch_google_news(kw, "en", limit):
                if s["url"] not in seen:
                    seen.add(s["url"])
                    out.append(s)
        except Exception:
            continue
    return out[:limit]
