"""Stores signals (one JSONL file per day), idea history, run state and user settings.

Files are split by who writes them so the two GitHub workflows never edit the same file:
  data/state.json            written by the main cycle (last report / idea times)
  data/settings.json         written by the Telegram listener (/frequency, /focus, /pause)
  data/telegram_state.json   written by the Telegram listener (update offset)
"""

import datetime as dt
import json

from .config import DATA_DIR, HISTORY_FILE, SIGNALS_DIR

STATE_FILE = DATA_DIR / "state.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
TELEGRAM_STATE_FILE = DATA_DIR / "telegram_state.json"

DEFAULT_SETTINGS = {
    "idea_every_days": 7,      # change from Telegram: /frequency 3
    "paused": False,           # /pause and /resume
    "extra_focus": "",         # /focus <text>, cleared with /focus reset
}


def load_json(path, default):
    if not path.exists():
        return dict(default) if isinstance(default, dict) else default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return dict(default) if isinstance(default, dict) else default
    if isinstance(default, dict):
        merged = dict(default)
        merged.update(data if isinstance(data, dict) else {})
        return merged
    return data


def save_json(path, data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def load_settings():
    return load_json(SETTINGS_FILE, DEFAULT_SETTINGS)


def save_settings(settings):
    save_json(SETTINGS_FILE, settings)


def load_state():
    return load_json(STATE_FILE, {"last_trend_report_at": None, "last_idea_at": None})


def save_state(state):
    save_json(STATE_FILE, state)


def _day_file(day):
    return SIGNALS_DIR / f"{day.isoformat()}.jsonl"


def load_signals(days, today):
    out, seen = [], set()
    for i in range(int(days)):
        path = _day_file(today - dt.timedelta(days=i))
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                sig = json.loads(line)
            except json.JSONDecodeError:
                continue
            if sig.get("id") in seen:
                continue
            seen.add(sig.get("id"))
            out.append(sig)
    return out


def save_signals(signals, today, lookback_days):
    """Append only signals not already stored in the lookback window. Returns count added."""
    SIGNALS_DIR.mkdir(parents=True, exist_ok=True)
    known = {s["id"] for s in load_signals(lookback_days, today)}
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    new = []
    for s in signals:
        if s["id"] in known:
            continue
        known.add(s["id"])
        s = dict(s)
        s.setdefault("collected_at", now)
        new.append(s)
    if new:
        with open(_day_file(today), "a", encoding="utf-8") as f:
            for s in new:
                f.write(json.dumps(s, ensure_ascii=False) + "\n")
    return len(new)


def prune_signals(keep_days, today):
    cutoff = today - dt.timedelta(days=int(keep_days))
    removed = 0
    for path in SIGNALS_DIR.glob("*.jsonl"):
        try:
            day = dt.date.fromisoformat(path.stem)
        except ValueError:
            continue
        if day < cutoff:
            path.unlink()
            removed += 1
    return removed


def load_history():
    if not HISTORY_FILE.exists():
        return []
    try:
        return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def append_history(entry):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    hist = load_history()
    hist.append(entry)
    HISTORY_FILE.write_text(json.dumps(hist, ensure_ascii=False, indent=2), encoding="utf-8")
