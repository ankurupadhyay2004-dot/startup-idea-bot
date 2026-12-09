"""Command line.

  python -m ideabot cycle                 # collect + trend report (+ idea if due). Runs every 6 h.
  python -m ideabot cycle --mode idea     # collect + idea now
  python -m ideabot cycle --mode trends   # collect + trend report now
  python -m ideabot collect               # only collect signals
  python -m ideabot listen                # handle Telegram messages once (GitHub)
  python -m ideabot listen --loop         # answer Telegram instantly (your computer)
  python -m ideabot telegram-test         # check Telegram setup

Add --mock to test everything without internet or Ollama.
"""

import argparse
import copy
import datetime as dt
import json
import sys

from . import report, sources, telegram
from .brainstorm import run_pipeline, run_trend_report
from .config import FIXTURES_DIR, REPORTS_DIR, load_config, local_now, local_today
from .llm import MockLLM, OllamaLLM
from .store import (
    append_history,
    load_history,
    load_settings,
    load_signals,
    load_state,
    prune_signals,
    save_signals,
    save_state,
)


def log(msg):
    print(msg, flush=True)


def _effective_cfg(cfg, settings, topic=None):
    cfg = copy.deepcopy(cfg)
    if settings.get("extra_focus"):
        cfg["focus"] += f"\n- EXTRA FOCUS set by the founder: {settings['extra_focus']}"
    if topic:
        cfg["focus"] += (
            f"\n\nSPECIAL REQUEST for this run from the founder: \"{topic}\". "
            "The ideas MUST be about this request."
        )
    return cfg


def _utcnow():
    return dt.datetime.now(dt.timezone.utc)


def _parse(ts):
    try:
        return dt.datetime.fromisoformat(ts)
    except (TypeError, ValueError):
        return None


# ── steps ──────────────────────────────────────────────────────────────────

def do_collect(cfg, mock):
    log("📥 Collecting signals")
    if mock:
        raw = json.loads((FIXTURES_DIR / "sample_signals.json").read_text(encoding="utf-8"))
        stamp = _utcnow().strftime("%Y%m%d%H%M%S%f")
        signals = [sources.make_signal(s["source"], s["title"], f"{s['url']}?run={stamp}", s.get("summary", "")) for s in raw]
        errors = []
    else:
        signals, errors = sources.collect_all(cfg, log)
    today = local_today(cfg)
    added = save_signals(signals, today, cfg["collection"]["lookback_days"])
    pruned = prune_signals(cfg["collection"]["keep_days"], today)
    log(f"  {len(signals)} fetched · {added} new · {len(errors)} source errors · {pruned} old files removed")
    return added, errors


def _make_llm(cfg, mock):
    if mock:
        return MockLLM(), None
    llm = OllamaLLM(cfg)
    try:
        llm.check()
        return llm, None
    except Exception as exc:
        log(f"  ⚠️ AI model unavailable: {exc}")
        return None, str(exc)


def do_trends(cfg, state, errors, mock, send):
    now = _utcnow()
    since = _parse(state.get("last_trend_report_at")) or (now - dt.timedelta(hours=6))
    recent = load_signals(2, local_today(cfg))
    new = [s for s in recent if (_parse(s.get("collected_at")) or now) > since]
    log(f"📈 Trend report: {len(new)} new signals since {since.isoformat(timespec='minutes')}")
    when = local_now(cfg)
    out_dir = REPORTS_DIR / "trends"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{when.strftime('%Y-%m-%d-%H%M')}.md"

    if not new:
        if send:
            telegram.notify(f"📈 Trend report, {report.fmt_time(when)}\nNo new signals since the last report.", log=log)
        state["last_trend_report_at"] = now.isoformat(timespec="seconds")
        return

    llm, err = _make_llm(cfg, mock)
    model = "mock" if mock else cfg["llm"]["model"]
    try:
        if llm is None:
            raise RuntimeError(err)
        result = run_trend_report(llm, cfg, new, log)
        md = report.trend_markdown(result, when, model, new, None, errors)
        msg = report.trend_telegram(result, when, len(new))
    except Exception as exc:
        log(f"  ⚠️ AI trend analysis failed, sending plain digest: {exc}")
        reason = str(exc)[:120]
        md = report.plain_digest_markdown(new, when, errors, reason)
        msg = report.plain_digest_telegram(new, when, reason)

    path.write_text(md, encoding="utf-8")
    log(f"  saved {path.relative_to(REPORTS_DIR.parent)}")
    if send:
        telegram.notify(msg, str(path), log=log)
    state["last_trend_report_at"] = now.isoformat(timespec="seconds")


def do_idea(cfg, state, topic, mock, send):
    log("💡 Idea run" + (f" (topic: {topic})" if topic else ""))
    signals = load_signals(cfg["collection"]["lookback_days"], local_today(cfg))
    if not signals:
        log("  no signals stored yet; run collect first")
        if send:
            telegram.notify("💡 I couldn't make an idea yet: no trend data collected. Try again after the next collection.", log=log)
        return
    llm, err = _make_llm(cfg, mock)
    if llm is None:
        if send:
            telegram.notify(f"⚠️ Idea run failed: AI model unavailable ({err[:150]}).", log=log)
        return
    when = local_now(cfg)
    try:
        result = run_pipeline(llm, cfg, signals, load_history(), log)
    except Exception as exc:
        log(f"  ✗ idea pipeline failed: {exc}")
        if send:
            telegram.notify(f"⚠️ Idea run failed: {str(exc)[:200]}", log=log)
        return

    related = [] if mock else sources.find_related(result["brief"]["search_keywords"])
    model = "mock" if mock else cfg["llm"]["model"]
    md = report.idea_markdown(result, when, model, related, topic)
    out_dir = REPORTS_DIR / "ideas"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{when.strftime('%Y-%m-%d')}-{report.slugify(result['winner']['name'])}.md"
    path.write_text(md, encoding="utf-8")
    log(f"  saved {path.relative_to(REPORTS_DIR.parent)}")

    w = result["winner"]
    append_history({
        "date": when.strftime("%Y-%m-%d"),
        "name": w["name"],
        "one_liner": w["one_liner"],
        "score": w["score"],
        "topic": topic or "",
        "report": str(path.relative_to(REPORTS_DIR.parent)),
    })
    if send:
        telegram.notify(report.idea_telegram(result, when), str(path), log=log)
    if not topic:  # topic requests don't reset the weekly clock
        state["last_idea_at"] = _utcnow().isoformat(timespec="seconds")


def idea_is_due(state, settings):
    last = _parse(state.get("last_idea_at"))
    if last is None:
        return True
    gap = dt.timedelta(days=int(settings["idea_every_days"])) - dt.timedelta(hours=3)
    return _utcnow() - last >= gap


def cmd_cycle(args, cfg):
    settings = load_settings()
    state = load_state()
    ecfg = _effective_cfg(cfg, settings, args.topic)
    send = not args.no_send
    mode = args.mode

    _, errors = do_collect(ecfg, args.mock)

    if mode == "trends" or (mode == "auto" and not settings["paused"]):
        do_trends(ecfg, state, errors, args.mock, send)
        save_state(state)
    elif mode == "auto":
        log("⏸ Paused: skipping automatic trend report")

    if mode == "idea" or (mode == "auto" and not settings["paused"] and idea_is_due(state, settings)):
        do_idea(ecfg, state, args.topic, args.mock, send)
        save_state(state)
    elif mode == "auto":
        log(f"💤 Idea not due yet (every {settings['idea_every_days']} day(s))")


def cmd_collect(args, cfg):
    do_collect(cfg, args.mock)


def cmd_listen(args, cfg):
    from .commands import dispatch_github, listen

    if args.loop:
        def runner(mode, topic):
            ns = argparse.Namespace(mode=mode, topic=topic, mock=args.mock, no_send=False)
            cmd_cycle(ns, cfg)
    else:
        runner = dispatch_github
    listen(runner, loop=args.loop, log=log)


def cmd_telegram_test(args, cfg):
    ok = telegram.notify("✅ Startup Idea Bot is connected! Send /help to see commands.", log=log)
    sys.exit(0 if ok else 1)


def main(argv=None):
    p = argparse.ArgumentParser(prog="ideabot", description="Trend research + startup idea bot")
    p.add_argument("--config", help="path to config.yaml")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("cycle", help="collect, trend report, idea when due")
    c.add_argument("--mode", choices=["auto", "trends", "idea"], default="auto")
    c.add_argument("--topic", default=None)
    c.add_argument("--mock", action="store_true", help="no internet / no Ollama (testing)")
    c.add_argument("--no-send", action="store_true", help="don't send to Telegram")
    c.set_defaults(func=cmd_cycle)

    c = sub.add_parser("collect", help="only collect signals")
    c.add_argument("--mock", action="store_true")
    c.set_defaults(func=cmd_collect)

    c = sub.add_parser("listen", help="handle Telegram messages")
    c.add_argument("--loop", action="store_true", help="keep running and answer instantly (your computer)")
    c.add_argument("--mock", action="store_true")
    c.set_defaults(func=cmd_listen)

    c = sub.add_parser("telegram-test", help="send a test message")
    c.set_defaults(func=cmd_telegram_test)

    args = p.parse_args(argv)
    if getattr(args, "topic", None) == "":
        args.topic = None
    cfg = load_config(args.config)
    args.func(args, cfg)


if __name__ == "__main__":
    main()
