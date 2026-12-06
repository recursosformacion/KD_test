# -*- coding: utf-8 -*-
"""Persisted success/failure history for candidate playback URLs."""
import json
import os
import tempfile
import time

MAX_ENTRIES = 800


def _read(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as stream:
            payload = json.load(stream)
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError, TypeError, UnicodeError):
        return {}


def _write(path, payload):
    if not path:
        return
    directory = os.path.dirname(os.path.abspath(path))
    try:
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        fd, temporary = tempfile.mkstemp(
            prefix="source-health-", suffix=".tmp", dir=directory
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, sort_keys=True)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.remove(temporary)
    except OSError:
        pass


def record_source_result(cache_path, url, ok):
    """Record one bounded availability result for a candidate URL."""
    key = str(url or "").strip().casefold()
    if not key:
        return
    payload = _read(cache_path)
    entry = payload.get(key)
    if not isinstance(entry, dict):
        entry = {"ok": 0, "fail": 0, "last_ok": 0.0, "last_fail": 0.0}
    now = time.time()
    if ok:
        entry["ok"] = int(entry.get("ok") or 0) + 1
        entry["last_ok"] = now
    else:
        entry["fail"] = int(entry.get("fail") or 0) + 1
        entry["last_fail"] = now
    payload[key] = entry
    if len(payload) > MAX_ENTRIES:
        ordered = sorted(
            payload.items(),
            key=lambda item: max(
                float(item[1].get("last_ok") or 0),
                float(item[1].get("last_fail") or 0),
            ),
            reverse=True,
        )
        payload = dict(ordered[:MAX_ENTRIES])
    _write(cache_path, payload)


def source_preference(cache_path, url):
    """Sort key: previously working URLs first, then unknown, then failures."""
    key = str(url or "").strip().casefold()
    entry = _read(cache_path).get(key) if key else None
    if not isinstance(entry, dict):
        return (1, 0, 0, 0.0)
    ok = int(entry.get("ok") or 0)
    fail = int(entry.get("fail") or 0)
    if ok:
        return (0, -ok, fail, -float(entry.get("last_ok") or 0))
    if fail:
        return (2, fail, 0, -float(entry.get("last_fail") or 0))
    return (1, 0, 0, 0.0)
