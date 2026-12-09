"""Turns pipeline results into Markdown reports and short Telegram messages."""

import re
import urllib.parse


def slugify(text):
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return text[:50] or "idea"


def fmt_time(t):
    return t.strftime("%d %b %Y, %I:%M %p IST").lstrip("0")


def _bullets(items):
    return "\n".join(f"- {i}" for i in items) if items else "- (none given)"


def _numbered(items):
    return "\n".join(f"{n}. {i}" for n, i in enumerate(items, 1)) if items else "1. (none given)"


def _google_trends(signals, n=10):
    return [s for s in signals if s.get("source", "").startswith("Google Trends")][:n]


# ── idea report ────────────────────────────────────────────────────────────

def idea_markdown(result, when, model, related, topic=None):
    w, b = result["winner"], result["brief"]
    play_q = urllib.parse.quote_plus(b["search_keywords"][0] if b["search_keywords"] else w["name"])
    crit = "\n".join(
        f"| {k.replace('_', ' ')} | {v:.0f}/5 |" for k, v in w.get("criteria", {}).items()
    )
    evidence = "\n".join(
        f"- [{s['title']}]({s['url']}) — *{s['source']}*" for s in result["evidence"] if s.get("url")
    ) or "- (no direct links for this idea's themes)"
    related_md = "\n".join(f"  - [{s['title']}]({s['url']}) — *{s['source']}*" for s in related) or "  - (none found)"
    runner = "\n".join(
        f"{n}. **{i['name']}** ({i['score']}/5): {i['one_liner']}"
        + (" *(similar to a past idea)*" if i.get("repeat_of_past") else "")
        for n, i in enumerate(result["ranked"][1:4], 2)
    ) or "(none)"
    themes = "\n".join(f"- **{tid}: {t['theme']}** — {t['why']}" for tid, t in result["themes"].items())
    topic_line = f"\n**Requested topic:** {topic}\n" if topic else ""

    return f"""# 💡 {w['name']}

*{w['one_liner']}*

**Date:** {fmt_time(when)} · **Score:** {w['score']}/5 · **Model:** {model} (open-source, via Ollama)
{topic_line}
> Written by an AI from public trend signals. Lines marked **(Assumption)** are not proven by the sources. Check them before you build.

## The problem
{b['problem']}

## Who it's for
{b['target_users']}

## The solution
{b['solution']}

**Key features**
{_bullets(b['key_features'])}

## Why now
{b['why_now']}

**Signals behind this idea (real links collected this week)**
{evidence}

## How it makes money
{b['monetization']}

## Running cost
{b['running_cost']}

## Competition
{b['competition']}

**Check it yourself:**
- Play Store search: https://play.google.com/store/search?q={play_q}&c=apps
- Related news found automatically (may include competitors, unverified):
{related_md}

## 4-week MVP plan
{_numbered(b['mvp_plan'])}

## Risks
{_bullets(b['risks'])}

## Assumptions to test
{_bullets(b['assumptions'])}

## How to validate before building
{_numbered(b['validation_steps'])}

## Scorecard
| Criterion | Score |
|---|---|
{crit}

{('**Judge note:** ' + w['score_reason']) if w.get('score_reason') else ''}

## Runner-up ideas this week
{runner}

## This week's themes
{themes}

---
*Read {result['signals_used']} signals from {result['sources_used']} sources.*
"""


def idea_telegram(result, when):
    w, b = result["winner"], result["brief"]
    runner = "\n".join(f"{n}. {i['name']}: {i['one_liner']}" for n, i in enumerate(result["ranked"][1:4], 2))
    return f"""💡 STARTUP IDEA, {fmt_time(when)}

{w['name']}
{w['one_liner']}

👥 Who: {_short(b['target_users'])}
😣 Problem: {_short(b['problem'])}
⏰ Why now: {_short(b['why_now'])}
💰 Money: {_short(b['monetization'])}
🧾 Running cost: {_short(b['running_cost'])}
⭐ Score: {w['score']}/5

Runner-ups:
{runner or '(none)'}

Full report attached: sources, MVP plan, risks and assumptions."""


def _short(text, n=220):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1] + "…"


# ── trend report ───────────────────────────────────────────────────────────

def trend_markdown(result, when, model, new_signals, sources_ok, errors):
    themes = []
    for tid, t in result["themes"].items():
        links = "\n".join(f"  - [{s['title']}]({s['url']}) — *{s['source']}*" for s in t.get("links", []) if s.get("url"))
        themes.append(f"### {t['theme']}\n{t['why']}\n{links}")
    sparks = _bullets([s["spark"] for s in result.get("sparks", [])])
    gt = _google_trends(new_signals)
    gt_md = "\n".join(f"{n}. {s['title']}" + (f" — {s['summary'][:90]}" if s.get("summary") else "")
                      for n, s in enumerate(gt, 1)) or "(no new Google Trends data this time)"
    err_md = ("\n\n**Sources that failed this time:**\n" + _bullets(errors)) if errors else ""
    return f"""# 📈 Trend report · {fmt_time(when)}

**New signals:** {len(new_signals)} · **Read by AI:** {result['signals_used']} · **Model:** {model}

> AI summary of public news, searches and posts. These are trends, not proven facts.

## Top trends
{chr(10).join(themes) if themes else '(the model found no clear trends this time)'}

## 💡 Idea sparks
{sparks}

## 🔎 Rising Google searches in India
{gt_md}
{err_md}
"""


def trend_telegram(result, when, new_count):
    lines = [f"📈 TREND REPORT, {fmt_time(when)}", f"{new_count} new signals", ""]
    for n, t in enumerate(list(result["themes"].values())[:6], 1):
        lines.append(f"{n}. {t['theme']}")
        if t.get("why"):
            lines.append(f"   {_short(t['why'], 160)}")
    if result.get("sparks"):
        lines += ["", "💡 Sparks:"] + [f"• {_short(s['spark'], 160)}" for s in result["sparks"]]
    lines += ["", "Full report with links attached."]
    return "\n".join(lines)


def plain_digest_markdown(signals, when, errors, reason):
    """Fallback report when the AI model is unavailable."""
    by_source = {}
    for s in signals:
        by_source.setdefault(s["source"], []).append(s)
    parts = []
    for src, items in sorted(by_source.items()):
        parts.append(f"### {src}\n" + "\n".join(f"- [{s['title']}]({s['url']})" for s in items[:8]))
    err_md = ("\n\n**Sources that failed:**\n" + _bullets(errors)) if errors else ""
    return f"""# 📰 Headlines digest · {fmt_time(when)}

> The AI model was not available ({reason}), so this is a plain list of new headlines.

**New signals:** {len(signals)}

{chr(10).join(parts) if parts else '(nothing new)'}
{err_md}
"""


def plain_digest_telegram(signals, when, reason):
    gt = _google_trends(signals, 8)
    lines = [f"📰 HEADLINES DIGEST, {fmt_time(when)}", f"(AI unavailable: {reason})", f"{len(signals)} new signals", ""]
    if gt:
        lines += ["Rising Google searches:"] + [f"• {s['title']}" for s in gt]
    lines += ["", "Full list attached."]
    return "\n".join(lines)
