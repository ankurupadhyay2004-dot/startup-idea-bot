"""The brainstorm pipeline.

signals ──► trends (per batch) ──► themes (merged) ──► ideas ──► scores ──► deep-dive on the winner

Python, not the model, keeps track of links and does the score maths, so every
link in the report comes from a real collected signal.
"""

import difflib
from collections import defaultdict

CRITERIA = {
    "bharat_fit": "Serves people in Tier 2/3 cities and villages of India (language, cheap phones, a real local need)",
    "zero_running_cost": "Can run at almost zero cost (offline-first, no paid API per user, free tiers). 5 = nearly free",
    "ad_revenue_potential": "Users open it often enough that ads can pay the bills",
    "daily_habit": "There is a natural reason to open it every day",
    "ease_of_mvp": "One person can build a first version in 2-4 weeks",
    "trend_strength": "The collected signals strongly support this need right now",
    "differentiation": "Clearly different from obvious existing apps. 5 = clear gap",
}

SYSTEM = (
    "You are a sharp, honest startup analyst who studies Indian and global trends. "
    "You think about real users, costs and competition. You always reply with valid JSON only."
)

BATCH_SIZE = 30
MAX_THEMES = 8


# ── helpers ────────────────────────────────────────────────────────────────

def select_signals(signals, max_n):
    """Pick a diverse set: newest first, round-robin across sources."""
    by_source = defaultdict(list)
    for s in signals:
        by_source[s.get("source", "?")].append(s)
    for lst in by_source.values():
        lst.sort(key=lambda s: s.get("published", ""), reverse=True)
    picked, queues = [], list(by_source.values())
    while queues and len(picked) < max_n:
        nxt = []
        for q in queues:
            if q and len(picked) < max_n:
                picked.append(q.pop(0))
            if q:
                nxt.append(q)
        queues = nxt
    return picked


def _signal_line(sid, s):
    summary = s.get("summary", "")
    summary = (summary[:140] + "…") if len(summary) > 140 else summary
    line = f"[{sid}] ({s.get('source', '')}) {s.get('title', '')}"
    return f"{line} — {summary}" if summary else line


def _as_list(value):
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _clamp_score(v):
    try:
        return max(1.0, min(5.0, float(v)))
    except (TypeError, ValueError):
        return 3.0


# ── steps ──────────────────────────────────────────────────────────────────

def extract_trends(llm, cfg, sig_map, log):
    ids = list(sig_map)
    raw = []
    for start in range(0, len(ids), BATCH_SIZE):
        batch = ids[start : start + BATCH_SIZE]
        lines = "\n".join(_signal_line(i, sig_map[i]) for i in batch)
        user = f"""FOCUS:
{cfg['focus']}

Below are news headlines, search trends and community posts from the last 7 days.
Each item has an id like [S12].

{lines}

Find up to 4 trends, needs or pain points in these items that could lead to a
startup idea matching the FOCUS.
Rules:
- Base every trend on the items and list the ids that support it in "evidence".
- Ignore pure celebrity, sports, crime or politics news unless it shows a real need.
- Keep "trend" under 15 words and "why" under 30 words.

Reply with JSON only:
{{"trends": [{{"trend": "...", "why": "...", "evidence": ["S3", "S7"]}}]}}"""
        log(f"    reading items {start + 1}-{start + len(batch)} …")
        out = llm.chat(SYSTEM, user, kind="trends", temperature=cfg["llm"]["temperature_analysis"])
        valid = set(batch)
        for t in (out.get("trends") or [])[:4]:
            if not isinstance(t, dict) or not t.get("trend"):
                continue
            ev = [e for e in _as_list(t.get("evidence")) if e in valid]
            raw.append({"trend": str(t["trend"]), "why": str(t.get("why", "")), "evidence": ev})
    return raw


def merge_trends(llm, cfg, raw, log):
    if len(raw) <= MAX_THEMES:
        return [{"theme": r["trend"], "why": r["why"], "evidence": r["evidence"]} for r in raw]
    rmap = {f"R{i + 1}": r for i, r in enumerate(raw)}
    lines = "\n".join(f"{rid}: {r['trend']} — {r['why']} (seen in {len(r['evidence'])} items)" for rid, r in rmap.items())
    user = f"""FOCUS:
{cfg['focus']}

These trends were found in this week's news and posts:
{lines}

Merge trends that mean the same thing and keep the {MAX_THEMES} strongest, most useful
themes for the FOCUS. Prefer themes seen in more items.
"from" must list the R ids you merged into that theme.

Reply with JSON only:
{{"themes": [{{"theme": "...", "why": "...", "from": ["R1", "R4"]}}]}}"""
    log("    merging similar trends …")
    out = llm.chat(SYSTEM, user, kind="merge", temperature=cfg["llm"]["temperature_analysis"])
    themes = []
    for t in (out.get("themes") or [])[:MAX_THEMES]:
        if not isinstance(t, dict) or not t.get("theme"):
            continue
        ev = []
        for rid in _as_list(t.get("from")):
            for e in rmap.get(rid, {}).get("evidence", []):
                if e not in ev:
                    ev.append(e)
        themes.append({"theme": str(t["theme"]), "why": str(t.get("why", "")), "evidence": ev})
    if not themes:  # model failed: fall back to the most-supported raw trends
        raw = sorted(raw, key=lambda r: len(r["evidence"]), reverse=True)[:MAX_THEMES]
        themes = [{"theme": r["trend"], "why": r["why"], "evidence": r["evidence"]} for r in raw]
    return themes


def generate_ideas(llm, cfg, theme_map, past_names, log):
    n = int(cfg["ideas"]["candidates_per_run"])
    lines = "\n".join(f"{tid}: {t['theme']} — {t['why']} (seen in {len(t['evidence'])} items)" for tid, t in theme_map.items())
    avoid = ", ".join(past_names) if past_names else "none yet"
    user = f"""FOCUS:
{cfg['focus']}

THEMES found in this week's trends:
{lines}

Do NOT repeat these recent ideas: {avoid}

Brainstorm {n} different startup ideas. Each must grow out of at least one theme.
Be concrete: who exactly uses it, what they do in the app, and why they come back.
Prefer ideas that are cheap to run (no paid AI per user, offline-first) and fit the FOCUS.
Write in {cfg['report_language']}.

Reply with JSON only:
{{"ideas": [{{"name": "short catchy name", "one_liner": "...", "target_user": "...",
"problem": "...", "solution": "...", "why_now": "...", "monetization": "...",
"running_cost": "...", "themes": ["T1"]}}]}}"""
    log("    brainstorming ideas …")
    out = llm.chat(SYSTEM, user, kind="ideas", temperature=cfg["llm"]["temperature_ideas"])
    ideas = []
    for idea in out.get("ideas") or []:
        if not isinstance(idea, dict) or not idea.get("name"):
            continue
        idea["themes"] = [t for t in _as_list(idea.get("themes")) if t in theme_map]
        for key in ("one_liner", "target_user", "problem", "solution", "why_now", "monetization", "running_cost"):
            idea[key] = str(idea.get(key, "") or "")
        ideas.append(idea)
    return ideas[: max(n, 1)]


def score_ideas(llm, cfg, ideas, past_names, log):
    weights = {k: float(v) for k, v in (cfg.get("scoring") or {}).items() if float(v) > 0}
    if not weights:
        weights = {k: 1.0 for k in CRITERIA}
    crit_lines = "\n".join(f"- {k}: {CRITERIA.get(k, k.replace('_', ' '))}" for k in weights)
    imap = {f"I{i + 1}": idea for i, idea in enumerate(ideas)}
    idea_lines = "\n".join(
        f"{iid}: {i['name']} — {i['one_liner']} Users: {i['target_user']}. Money: {i['monetization']}. Cost: {i['running_cost']}"
        for iid, i in imap.items()
    )
    example = ", ".join(f'"{k}": 3' for k in weights)
    user = f"""Rate each idea from 1 (bad) to 5 (great) on every criterion.
Be strict and honest. Use the full 1-5 range; not everything is a 4.

Criteria:
{crit_lines}

Ideas:
{idea_lines}

Reply with JSON only:
{{"scores": [{{"idea": "I1", {example}, "reason": "one honest sentence"}}]}}"""
    log("    scoring ideas …")
    out = llm.chat(SYSTEM, user, kind="scores", temperature=cfg["llm"]["temperature_analysis"])
    by_id = {}
    for s in out.get("scores") or []:
        if isinstance(s, dict) and s.get("idea") in imap:
            by_id[s["idea"]] = s

    past_lower = [p.lower() for p in past_names]
    for iid, idea in imap.items():
        s = by_id.get(iid, {})
        crit = {k: _clamp_score(s.get(k)) for k in weights}
        total = sum(crit[k] * w for k, w in weights.items()) / sum(weights.values())
        name = idea["name"].lower()
        dup = any(difflib.SequenceMatcher(None, name, p).ratio() > 0.75 for p in past_lower)
        if dup:
            total *= 0.5
        idea["criteria"] = crit
        idea["score"] = round(total, 2)
        idea["score_reason"] = str(s.get("reason", "") or "")
        idea["repeat_of_past"] = dup
        idea["rated"] = bool(s)
    return sorted(ideas, key=lambda i: i["score"], reverse=True)


def deep_dive(llm, cfg, idea, theme_map, sig_map, log):
    ev_lines = []
    for tid in idea.get("themes", []):
        t = theme_map[tid]
        ev_lines.append(f"{tid}: {t['theme']} — {t['why']}")
        for sid in t["evidence"][:4]:
            s = sig_map.get(sid)
            if s:
                ev_lines.append(f"   - {s['title']} ({s['source']})")
    evidence = "\n".join(ev_lines) or "(no linked evidence)"
    fields = "\n".join(
        f"{k}: {idea.get(k, '')}"
        for k in ("name", "one_liner", "target_user", "problem", "solution", "why_now", "monetization", "running_cost")
    )
    user = f"""FOCUS:
{cfg['focus']}

CHOSEN IDEA:
{fields}

SUPPORTING THEMES AND EVIDENCE (from this week's news and posts):
{evidence}

Write a practical, honest startup brief for a solo founder in India.
Rules:
- Anything NOT backed by the evidence above must start with "(Assumption)".
- Do not invent statistics, prices, user numbers or company names. If you guess, mark it "(Assumption)".
- MVP plan must be doable by one person in about 4 weeks with free tools.
- search_keywords: 2-4 short phrases someone would type to find competing apps.
Write in {cfg['report_language']}.

Reply with JSON only:
{{"problem": "...", "target_users": "...", "solution": "...", "key_features": ["..."],
"why_now": "...", "monetization": "...", "running_cost": "...", "competition": "...",
"mvp_plan": ["Week 1: ..."], "risks": ["..."], "assumptions": ["..."],
"validation_steps": ["..."], "search_keywords": ["..."]}}"""
    log("    writing the full brief for the winner …")
    out = llm.chat(SYSTEM, user, kind="deep_dive", temperature=cfg["llm"]["temperature_analysis"])
    brief = {}
    for key in ("problem", "target_users", "solution", "why_now", "monetization", "running_cost", "competition"):
        val = out.get(key)
        brief[key] = str(val) if val else str(idea.get(key, "") or "")
    for key in ("key_features", "mvp_plan", "risks", "assumptions", "validation_steps", "search_keywords"):
        brief[key] = _as_list(out.get(key))
    if not brief["search_keywords"]:
        brief["search_keywords"] = [idea["name"]]
    return brief


# ── 6-hourly trend report ──────────────────────────────────────────────────

def idea_sparks(llm, cfg, theme_map, log):
    lines = "\n".join(f"{tid}: {t['theme']} — {t['why']}" for tid, t in theme_map.items())
    user = f"""FOCUS:
{cfg['focus']}

Trends found in the last few hours:
{lines}

Give 3 quick, one-line startup idea seeds inspired by these trends (not full plans).
Write in {cfg['report_language']}.

Reply with JSON only:
{{"sparks": [{{"spark": "one line idea", "theme": "T1"}}]}}"""
    log("    writing idea sparks …")
    out = llm.chat(SYSTEM, user, kind="sparks", temperature=cfg["llm"]["temperature_ideas"])
    sparks = []
    for s in (out.get("sparks") or [])[:3]:
        if isinstance(s, dict) and s.get("spark"):
            sparks.append({"spark": str(s["spark"]), "theme": s.get("theme") if s.get("theme") in theme_map else None})
    return sparks


def run_trend_report(llm, cfg, signals, log=print):
    chosen = select_signals(signals, int(cfg["collection"]["max_signals_for_brainstorm"]))
    sig_map = {f"S{i + 1}": s for i, s in enumerate(chosen)}
    log(f"  Trend report: reading {len(sig_map)} new signals")
    raw = extract_trends(llm, cfg, sig_map, log)
    themes = merge_trends(llm, cfg, raw, log) if raw else []
    theme_map = {f"T{i + 1}": t for i, t in enumerate(themes)}
    sparks = idea_sparks(llm, cfg, theme_map, log) if theme_map else []
    for t in theme_map.values():
        t["links"] = [sig_map[s] for s in t["evidence"] if s in sig_map][:3]
    return {"themes": theme_map, "sparks": sparks, "signals_used": len(sig_map)}


# ── full idea run ──────────────────────────────────────────────────────────

def run_pipeline(llm, cfg, signals, history, log=print):
    chosen = select_signals(signals, int(cfg["collection"]["max_signals_for_brainstorm"]))
    sig_map = {f"S{i + 1}": s for i, s in enumerate(chosen)}
    log(f"  Step 1/5: finding trends in {len(sig_map)} signals")
    raw = extract_trends(llm, cfg, sig_map, log)
    if not raw:
        raise RuntimeError("The model found no trends. Check the signals and the model.")

    log(f"  Step 2/5: merging {len(raw)} trends into themes")
    themes = merge_trends(llm, cfg, raw, log)
    theme_map = {f"T{i + 1}": t for i, t in enumerate(themes)}

    past = [h.get("name", "") for h in history][-int(cfg["ideas"]["avoid_last_n_ideas"]):]
    log(f"  Step 3/5: brainstorming from {len(theme_map)} themes")
    ideas = generate_ideas(llm, cfg, theme_map, past, log)
    if not ideas:
        raise RuntimeError("The model produced no ideas.")

    log(f"  Step 4/5: scoring {len(ideas)} ideas")
    ranked = score_ideas(llm, cfg, ideas, past, log)
    winner = ranked[0]

    log(f"  Step 5/5: deep-dive on '{winner['name']}'")
    brief = deep_dive(llm, cfg, winner, theme_map, sig_map, log)

    evidence = []
    for tid in winner.get("themes", []):
        for sid in theme_map[tid]["evidence"]:
            s = sig_map.get(sid)
            if s and s not in evidence:
                evidence.append(s)

    return {
        "winner": winner,
        "brief": brief,
        "ranked": ranked,
        "themes": theme_map,
        "evidence": evidence[:8],
        "signals_used": len(sig_map),
        "sources_used": len({s["source"] for s in chosen}),
    }
