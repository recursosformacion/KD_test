# -*- coding: utf-8 -*-
"""Persistent provider and host circuit breakers for metadata sources."""
import json
import os
import socket
import tempfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit


DEFAULT_COOLDOWNS = {
    "dns_error": 60 * 60,
    "conn_reset": 45 * 60,
    "timeout": 10 * 60,
    "http_error": 10 * 60,
    "parse_error": 30 * 60,
    "rate_limited": 15 * 60,
}
_HOST_COOLDOWN_ERRORS = ("dns_error", "conn_reset", "timeout", "rate_limited")


def classify_source_error(exc):
    """Map transport and response exceptions to stable diagnostic states."""
    if isinstance(exc, HTTPError):
        if exc.code == 429:
            return "rate_limited"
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


def _source_host(source_url):
    try:
        return (urlsplit(str(source_url or "")).hostname or "").casefold()
    except ValueError:
        return ""


def _retry_after_seconds(exc):
    """Read an optional Retry-After header from a rate-limit response."""
    if not isinstance(exc, HTTPError):
        return 0
    try:
        raw = (exc.headers or {}).get("Retry-After", "")
    except AttributeError:
        return 0
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        return 0
    return max(0, min(value, 3600))


class SourceCircuitBreaker:
    """Track provider health and shared transport health per host.

    Legal/authorization status is deliberately outside this component. Empty
    responses are valid technical responses and never open either circuit.
    """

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
            fd, temporary = tempfile.mkstemp(
                prefix="source-circuit-", suffix=".tmp", dir=directory
            )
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

    def _record_failure(self, key, error_type, exc, failed_at, cooldown):
        state = self._states.setdefault(key, {})
        failures = int(state.get("consecutive_failures") or 0) + 1
        state.update({
            "status": error_type,
            "last_failure": failed_at,
            "last_attempt": failed_at,
            "consecutive_failures": failures,
            "retry_at": failed_at + cooldown,
            "cooldown_seconds": cooldown,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:500],
        })
        return state

    def run(self, source_id, fetcher, context=None, source_url=""):
        """Return (rows, diagnostic); fetcher receives the supplied context."""
        source_id = str(source_id or "").strip().casefold()
        if not source_id:
            raise ValueError("source_id no puede estar vacío")
        context = dict(context or {})
        host = _source_host(source_url)
        host_key = "host:" + host if host else ""
        now = self.clock()

        with self._lock:
            provider_state = self._states.get(source_id, {})
            remaining = self._remaining(provider_state, now)
            if remaining:
                return None, self._diagnostic(
                    source_id, provider_state, "cooldown", remaining,
                    host=host, scope="provider",
                )
            if host_key:
                host_state = self._states.get(host_key, {})
                remaining = self._remaining(host_state, now)
                if remaining:
                    return None, self._diagnostic(
                        source_id, host_state, "cooldown", remaining,
                        host=host, scope="host",
                    )
            provider_state["attempts"] = int(provider_state.get("attempts") or 0) + 1
            provider_state["last_attempt"] = now
            if source_url:
                provider_state["source_url"] = str(source_url)
            self._states[source_id] = provider_state
            self._save()

        try:
            value = fetcher(**context)
            rows = list(value or [])
            status = "ok" if rows else "empty"
            with self._lock:
                provider_state = self._states.setdefault(source_id, {})
                provider_state.update({
                    "status": status,
                    "last_success": self.clock(),
                    "consecutive_failures": 0,
                    "retry_at": 0,
                    "error_type": "",
                    "error_message": "",
                })
                if host_key:
                    host_state = self._states.setdefault(host_key, {})
                    host_state.update({
                        "status": "ok",
                        "last_success": self.clock(),
                        "consecutive_failures": 0,
                        "retry_at": 0,
                        "error_type": "",
                        "error_message": "",
                    })
                self._save()
                diagnostic = self._diagnostic(
                    source_id, provider_state, status, 0, host=host
                )
            return rows, diagnostic
        except Exception as exc:
            error_type = classify_source_error(exc)
            failed_at = self.clock()
            cooldown = max(1, int(self.cooldowns.get(error_type, 600)))
            if error_type == "rate_limited":
                retry_after = _retry_after_seconds(exc)
                if retry_after:
                    cooldown = max(60, retry_after)
            with self._lock:
                provider_state = self._record_failure(
                    source_id, error_type, exc, failed_at, cooldown
                )
                if host_key and error_type in _HOST_COOLDOWN_ERRORS:
                    self._record_failure(
                        host_key, error_type, exc, failed_at, cooldown
                    )
                elif host_key and error_type == "parse_error":
                    # The host answered; a response-format problem is provider-specific.
                    host_state = self._states.setdefault(host_key, {})
                    host_state.update({
                        "status": "ok",
                        "last_success": failed_at,
                        "consecutive_failures": 0,
                        "retry_at": 0,
                    })
                self._save()
                scope = "host" if host_key and error_type in _HOST_COOLDOWN_ERRORS else "provider"
                diagnostic = self._diagnostic(
                    source_id, provider_state, error_type, cooldown,
                    host=host, scope=scope,
                )
            return None, diagnostic

    def _diagnostic(self, source_id, state, status, remaining, host="", scope="provider"):
        return {
            "provider_id": source_id,
            "source_host": host,
            "cooldown_scope": scope,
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
        """Return provider and host health without performing network I/O."""
        now = self.clock()
        with self._lock:
            result = []
            for key in sorted(self._states):
                state = self._states[key]
                remaining = self._remaining(state, now)
                result.append(self._diagnostic(
                    key.split(":", 1)[-1] if key.startswith("host:") else key,
                    state,
                    "cooldown" if remaining else state.get("status", "unknown"),
                    remaining,
                    host=key[5:] if key.startswith("host:") else "",
                    scope="host" if key.startswith("host:") else "provider",
                ))
            return result


def fetch_with_circuit_breaker(source_id, fetcher, context=None, breaker=None, source_url=""):
    """Reusable metadata-provider wrapper; it never handles playback media."""
    manager = breaker or SourceCircuitBreaker()
    return manager.run(source_id, fetcher, context, source_url=source_url)
