# -*- coding: utf-8 -*-
"""Persistent per-provider circuit breaker for metadata-only HTTP sources."""
import json
import os
import socket
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError


DEFAULT_COOLDOWNS = {
    "dns_error": 60 * 60,
    "conn_reset": 45 * 60,
    "timeout": 10 * 60,
    "http_error": 10 * 60,
    "parse_error": 30 * 60,
}
_ERROR_LEVELS = {
    "dns_error": "error",
    "conn_reset": "error",
    "timeout": "warning",
    "http_error": "warning",
    "parse_error": "warning",
}


def classify_source_error(exc):
    """Map transport and response exceptions to stable diagnostic states."""
    if isinstance(exc, HTTPError):
        return "http_error"
    if isinstance(exc, URLError):
        reason = exc.reason
        if isinstance(reason, socket.gaierror):
            return "dns_error"
        if isinstance(reason, (socket.timeout, TimeoutError)):
            return "timeout"
        if isinstance(reason, (ConnectionResetError, ConnectionAbortedError)):
            return "conn_reset"
        if isinstance(reason, OSError) and getattr(reason, "winerror", None) == 10054:
            return "conn_reset"
    if isinstance(exc, socket.gaierror):
        return "dns_error"
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(exc, (ConnectionResetError, ConnectionAbortedError)):
        return "conn_reset"
    if isinstance(exc, OSError) and getattr(exc, "winerror", None) == 10054:
        return "conn_reset"
    if isinstance(exc, (ValueError, UnicodeError, json.JSONDecodeError)):
        return "parse_error"
    return "http_error" if isinstance(exc, OSError) else "parse_error"


class SourceCircuitBreaker:
    """Persist failure state and suppress requests until their cooldown expires."""

    def __init__(self, state_path=None, cooldowns=None, clock=None, logger=None):
        self.state_path = state_path
        self.cooldowns = dict(DEFAULT_COOLDOWNS)
        self.cooldowns.update(cooldowns or {})
        self.clock = clock or time.time
        self.logger = logger
        self._lock = threading.RLock()
        self._states = self._load()

    def _load(self):
        if not self.state_path or not os.path.isfile(self.state_path):
            return {}
        try:
            with open(self.state_path, "r", encoding="utf-8") as stream:
                payload = json.load(stream)
            return {
                str(key): value for key, value in payload.items()
                if isinstance(value, dict)
            } if isinstance(payload, dict) else {}
        except (OSError, ValueError, TypeError, UnicodeError):
            return {}

    def _save(self):
        if not self.state_path:
            return
        directory = os.path.dirname(os.path.abspath(self.state_path))
        try:
            if not os.path.isdir(directory):
                os.makedirs(directory)
            fd, temporary = tempfile.mkstemp(prefix="source-circuit-", suffix=".tmp", dir=directory)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as stream:
                    json.dump(self._states, stream, ensure_ascii=False, sort_keys=True)
                    stream.flush()
                    try:
                        os.fsync(stream.fileno())
                    except OSError:
                        pass
                os.replace(temporary, self.state_path)
            finally:
                if os.path.exists(temporary):
                    os.remove(temporary)
        except OSError as exc:
            if self.logger:
                self.logger("No se pudo guardar el circuit breaker: {}".format(exc))

    def _remaining(self, state, now=None):
        now = self.clock() if now is None else now
        try:
            retry_at = float(state.get("retry_at") or 0)
        except (TypeError, ValueError):
            retry_at = 0
        return max(0, int(retry_at - now))

    def run(self, source_id, fetcher, context=None, source_url=''):
        """Return (value, diagnostic); fetcher receives the supplied context."""
        source_id = str(source_id or "").strip().casefold()
        if not source_id:
            raise ValueError("source_id no puede estar vacío")
        context = dict(context or {})
        now = self.clock()
        with self._lock:
            state = self._states.get(source_id, {})
            remaining = self._remaining(state, now)
            if remaining:
                diagnostic = self._diagnostic(source_id, state, "cooldown", remaining)
                return None, diagnostic
            state["attempts"] = int(state.get("attempts") or 0) + 1
            state["last_attempt"] = now
            if source_url:
                state["source_url"] = str(source_url)
            self._states[source_id] = state
            self._save()

        try:
            value = fetcher(**context)
            rows = list(value or [])
            status = "ok" if rows else "empty"
            with self._lock:
                state = self._states.setdefault(source_id, {})
                state.update({
                    "status": status,
                    "last_success": self.clock(),
                    "consecutive_failures": 0,
                    "retry_at": 0,
                    "error_type": "",
                    "error_message": "",
                })
                self._save()
                diagnostic = self._diagnostic(source_id, state, status, 0)
            return rows, diagnostic
        except Exception as exc:
            error_type = classify_source_error(exc)
            failed_at = self.clock()
            cooldown = max(1, int(self.cooldowns.get(error_type, 600)))
            with self._lock:
                state = self._states.setdefault(source_id, {})
                failures = int(state.get("consecutive_failures") or 0) + 1
                state.update({
                    "status": error_type,
                    "last_failure": failed_at,
                    "consecutive_failures": failures,
                    "retry_at": failed_at + cooldown,
                    "cooldown_seconds": cooldown,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc)[:500],
                })
                self._save()
                diagnostic = self._diagnostic(source_id, state, error_type, cooldown)
            return None, diagnostic

    def _diagnostic(self, source_id, state, status, remaining):
        return {
            "provider_id": source_id,
            "source_url": state.get("source_url", ""),
            "status": status,
            "received": 0,
            "accepted": 0,
            "elapsed_ms": 0,
            "error": state.get("error_message", ""),
            "error_type": state.get("error_type", ""),
            "last_attempt": state.get("last_attempt", 0),
            "last_failure": state.get("last_failure", 0),
            "last_success": state.get("last_success", 0),
            "consecutive_failures": int(state.get("consecutive_failures") or 0),
            "attempts": int(state.get("attempts") or 0),
            "retry_at": state.get("retry_at", 0),
            "cooldown_remaining": remaining,
        }

    def snapshot(self):
        """Return a stable diagnostic snapshot without performing network I/O."""
        now = self.clock()
        with self._lock:
            result = []
            for source_id in sorted(self._states):
                state = self._states[source_id]
                result.append(self._diagnostic(
                    source_id, state,
                    "cooldown" if self._remaining(state, now) else state.get("status", "unknown"),
                    self._remaining(state, now),
                ))
            return result


def fetch_with_circuit_breaker(source_id, fetcher, context=None, breaker=None, source_url=""):
    """Reusable provider wrapper; fetcher must return metadata records, not media."""
    manager = breaker or SourceCircuitBreaker()
    return manager.run(source_id, fetcher, context, source_url=source_url)
