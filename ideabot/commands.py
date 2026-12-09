"""Telegram commands: lets you control the bot by sending it messages.

Two ways to run it:
  • On GitHub (default): a workflow checks for new messages every ~15 minutes and
    starts the main workflow when you ask for an idea or a trend report.
  • On your own computer: `python -m ideabot listen --loop` answers instantly.
Only messages from YOUR chat (TELEGRAM_CHAT_ID) are obeyed; everyone else is ignored.
"""

import os
import re
import time

import requests

from . import telegram
from .store import TELEGRAM_STATE_FILE, load_json, load_settings, load_state, save_json, save_settings

HELP = """🤖 Startup Idea Bot: commands

/idea: get a startup idea now
/idea farmers: get an idea on a topic
(or just type anything, like "idea for students")
/trends: get a trend report now
/frequency 7: send an idea every 7 days (1-60)
/focus <text>: add a permanent focus, e.g. /focus women in villages
/focus reset: remove the extra focus
/pause: stop automatic reports and ideas
/resume: start them again
/status: show settings and last runs
/help: show this message

⏱ Automatic: trend report every 6 hours, idea every N days."""

GENERIC_WORDS = {
    "give", "me", "an", "a", "idea", "ideas", "now", "please", "pls", "plz", "new", "startup", "one",
    "send", "bhejo", "do", "de", "dedo", "chahiye", "ek", "koi", "some", "another", "the", "get", "i", "want",
    "need", "hi", "hello", "hey", "bot", "today", "abhi", "nayi", "naya",
}


def _topic_from_text(text):
    words = re.findall(r"[\wऀ-ॿ]+", text.lower())
    meaningful = [w for w in words if w not in GENERIC_WORDS]
    return text.strip() if meaningful else None


def _status_text(settings, state):
    def show(v):
        return v.replace("T", " ")[:16] + " UTC" if v else "never"

    extra = settings.get("extra_focus") or "(none)"
    return (
        "📊 Status\n\n"
        f"Idea every: {settings['idea_every_days']} day(s)\n"
        f"Paused: {'yes' if settings['paused'] else 'no'}\n"
        f"Extra focus: {extra}\n"
        f"Last trend report: {show(state.get('last_trend_report_at'))}\n"
        f"Last idea: {show(state.get('last_idea_at'))}"
    )


def dispatch_github(mode, topic=None):
    """Start the main GitHub workflow (used when the listener runs on GitHub)."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    token = os.environ.get("GITHUB_TOKEN")
    ref = os.environ.get("GITHUB_REF_NAME", "main")
    if not repo or not token:
        raise RuntimeError("GITHUB_REPOSITORY / GITHUB_TOKEN not set")
    resp = requests.post(
        f"https://api.github.com/repos/{repo}/actions/workflows/main.yml/dispatches",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
        json={"ref": ref, "inputs": {"mode": mode, "topic": topic or ""}},
        timeout=30,
    )
    if resp.status_code not in (201, 204):
        raise RuntimeError(f"GitHub dispatch failed: HTTP {resp.status_code} {resp.text[:200]}")


def handle_text(text, runner, reply):
    """Process one message. `runner(mode, topic)` starts work; `reply(text)` answers."""
    text = (text or "").strip()
    if not text:
        return
    settings = load_settings()
    cmd, _, arg = text.partition(" ")
    cmd = cmd.lower().split("@")[0]
    arg = arg.strip()

    if cmd in ("/start", "/help"):
        reply(HELP)
    elif cmd == "/status":
        reply(_status_text(settings, load_state()))
    elif cmd == "/frequency":
        try:
            days = int(arg)
            assert 1 <= days <= 60
        except (ValueError, AssertionError):
            reply("Send a number of days from 1 to 60, e.g. /frequency 7")
            return
        settings["idea_every_days"] = days
        save_settings(settings)
        reply(f"✅ Done. I'll send an idea every {days} day(s).")
    elif cmd == "/focus":
        if not arg:
            reply(f"Current extra focus: {settings.get('extra_focus') or '(none)'}\nSet one with /focus <text>")
        elif arg.lower() == "reset":
            settings["extra_focus"] = ""
            save_settings(settings)
            reply("✅ Extra focus removed.")
        else:
            settings["extra_focus"] = arg[:500]
            save_settings(settings)
            reply(f"✅ From now on I'll also focus on: {arg[:500]}")
    elif cmd == "/pause":
        settings["paused"] = True
        save_settings(settings)
        reply("⏸ Paused. No automatic reports or ideas. You can still use /idea and /trends. /resume to restart.")
    elif cmd == "/resume":
        settings["paused"] = False
        save_settings(settings)
        reply("▶️ Resumed. Trend reports every 6 hours and ideas on schedule.")
    elif cmd == "/trends":
        reply("📈 Working on a fresh trend report. It usually arrives in 20-40 minutes.")
        runner("trends", None)
    elif cmd == "/idea":
        topic = _topic_from_text(arg) if arg else None
        about = f" about \"{topic}\"" if topic else ""
        reply(f"💡 Got it! Researching an idea{about}. It usually arrives in 30-60 minutes.")
        runner("idea", topic)
    elif cmd.startswith("/"):
        reply("I don't know that command. Send /help to see what I can do.")
    else:  # plain text = idea request
        topic = _topic_from_text(text)
        about = f" about \"{topic}\"" if topic else ""
        reply(f"💡 Got it! Researching an idea{about}. It usually arrives in 30-60 minutes.")
        runner("idea", topic)


def listen(runner, loop=False, log=print):
    token, chat_id = telegram.credentials()
    if not token or not chat_id:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID first.")
    tstate = load_json(TELEGRAM_STATE_FILE, {"offset": 0})

    def reply(msg):
        try:
            telegram.send_message(token, chat_id, msg)
        except Exception as exc:
            log(f"  ✗ reply failed: {exc}")

    while True:
        updates = telegram.get_updates(token, tstate["offset"], timeout=50 if loop else 0)
        requested = {}
        for upd in updates:
            tstate["offset"] = max(tstate["offset"], upd["update_id"] + 1)
            msg = upd.get("message") or {}
            if str(msg.get("chat", {}).get("id")) != str(chat_id):
                log(f"  ignored message from another chat ({msg.get('chat', {}).get('id')})")
                continue
            log(f"  message: {msg.get('text', '')[:80]!r}")

            def queue(mode, topic):
                requested[(mode, topic or "")] = (mode, topic)

            handle_text(msg.get("text", ""), queue if not loop else runner, reply)

        if not loop:
            # On GitHub: start each requested job once, even if asked twice.
            for mode, topic in requested.values():
                try:
                    runner(mode, topic)
                    log(f"  ✓ started {mode} run" + (f" (topic: {topic})" if topic else ""))
                except Exception as exc:
                    log(f"  ✗ could not start {mode}: {exc}")
                    reply(f"⚠️ Could not start the {mode} run: {exc}")
        save_json(TELEGRAM_STATE_FILE, tstate)
        if not loop:
            log(f"  processed {len(updates)} update(s)")
            return
        time.sleep(1)
