"""Minimal Telegram Bot API client (no extra libraries)."""

import os

import requests

API = "https://api.telegram.org/bot{token}/{method}"


class TelegramError(Exception):
    pass


def credentials():
    return os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(), os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def _call(token, method, *, data=None, files=None, params=None, timeout=60):
    resp = requests.post(API.format(token=token, method=method), data=data, files=files, params=params, timeout=timeout)
    try:
        body = resp.json()
    except ValueError:
        raise TelegramError(f"{method}: HTTP {resp.status_code}")
    if not body.get("ok"):
        raise TelegramError(f"{method}: {body.get('description', 'unknown error')}")
    return body.get("result")


def _chunks(text, size=3900):
    text = text or ""
    while text:
        if len(text) <= size:
            yield text
            return
        cut = text.rfind("\n", 0, size)
        cut = cut if cut > size // 2 else size
        yield text[:cut]
        text = text[cut:].lstrip("\n")


def send_message(token, chat_id, text):
    for chunk in _chunks(text):
        _call(token, "sendMessage", data={"chat_id": chat_id, "text": chunk, "disable_web_page_preview": "true"})


def send_document(token, chat_id, path, caption=""):
    with open(path, "rb") as f:
        _call(
            token,
            "sendDocument",
            data={"chat_id": chat_id, "caption": caption[:1000]},
            files={"document": (os.path.basename(path), f, "text/markdown")},
            timeout=120,
        )


def notify(text, file_path=None, log=print):
    """Send text (+ optional file) to the configured chat. Never crashes the run."""
    token, chat_id = credentials()
    if not token or not chat_id:
        log("  (Telegram not configured: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. Skipping send.)")
        return False
    try:
        send_message(token, chat_id, text)
        if file_path:
            send_document(token, chat_id, file_path)
        log("  ✓ sent to Telegram")
        return True
    except Exception as exc:
        log(f"  ✗ Telegram send failed: {exc}")
        return False


def get_updates(token, offset, timeout=0):
    params = {"offset": offset, "timeout": timeout, "allowed_updates": '["message"]'}
    return _call(token, "getUpdates", params=params, timeout=timeout + 30) or []
