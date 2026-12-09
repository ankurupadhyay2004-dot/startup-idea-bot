"""Paths, settings and time helpers."""

import datetime as dt
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SIGNALS_DIR = DATA_DIR / "signals"
HISTORY_FILE = DATA_DIR / "history.json"
REPORTS_DIR = ROOT / "reports"
FIXTURES_DIR = ROOT / "fixtures"


def load_config(path=None):
    path = Path(path) if path else ROOT / "config.yaml"
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    llm = cfg.setdefault("llm", {})
    llm["model"] = os.environ.get("IDEABOT_MODEL") or llm.get("model", "qwen2.5:7b")
    llm["url"] = (os.environ.get("IDEABOT_OLLAMA_URL") or llm.get("url", "http://localhost:11434")).rstrip("/")
    llm.setdefault("num_ctx", 8192)
    llm.setdefault("temperature_analysis", 0.3)
    llm.setdefault("temperature_ideas", 0.9)
    llm.setdefault("timeout_seconds", 1800)

    col = cfg.setdefault("collection", {})
    col.setdefault("max_signals_per_source", 25)
    col.setdefault("max_signals_for_brainstorm", 200)
    col.setdefault("lookback_days", 7)
    col.setdefault("keep_days", 30)

    ideas = cfg.setdefault("ideas", {})
    ideas.setdefault("candidates_per_run", 6)
    ideas.setdefault("avoid_last_n_ideas", 30)
    ideas.setdefault("runner_ups_in_report", 3)

    cfg.setdefault("scoring", {})
    cfg.setdefault("sources", {})
    cfg.setdefault("timezone_offset_hours", 5.5)
    cfg.setdefault("report_language", "simple English")
    cfg.setdefault("focus", "Find good startup ideas.")
    cfg.setdefault("bot_name", "Startup Idea Bot")
    return cfg


def local_now(cfg):
    offset = dt.timedelta(hours=float(cfg.get("timezone_offset_hours", 5.5)))
    return dt.datetime.now(dt.timezone.utc) + offset


def local_today(cfg):
    return local_now(cfg).date()
