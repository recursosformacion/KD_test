# -*- coding: utf-8 -*-
"""Persistent Telegram API cooldown shared by all MatchFinder scans."""
import json
import os
import tempfile
import time


def _state_path(session_path):
    profile = os.path.dirname(os.path.abspath(session_path or "."))
    return os.path.join(profile, "telegram_cooldown.json")


def remaining_seconds(session_path, now=None):
    """Return the remaining global Telegram cooldown, or zero when expired."""
    path = _state_path(session_path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            state = json.load(handle)
        until = float(state.get("cooldown_until") or 0)
    except (OSError, ValueError, TypeError):
        return 0
    return max(0, int(until - (time.time() if now is None else now) + 0.999))


def record_flood_wait(session_path, seconds, now=None):
    """Persist Telegram's FloodWait as a global API cooldown."""
    duration = max(1, int(seconds or 1))
    current = time.time() if now is None else now
    path = _state_path(session_path)
    directory = os.path.dirname(path)
    state = {
        "cooldown_until": current + duration,
        "recorded_at": current,
        "duration_seconds": duration,
    }
    fd, temporary = tempfile.mkstemp(prefix="telegram-cooldown-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(state, handle)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)
    return duration
