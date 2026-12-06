# -*- coding: utf-8 -*-
"""Common registry for football fixture and broadcaster-metadata providers.
Providers are collected concurrently and identical requests are cached in memory.
Broadcast rows may carry the provider-published URL for the independent
DaddyLive fallback; this layer never resolves or authorizes that URL.
"""
import copy
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Event, RLock
from resources.lib.source_circuit_breaker import (
    SourceCircuitBreaker,
    fetch_with_circuit_breaker,
)
_RECORD_FIELDS = {
    "fixture": (
        "id", "league", "home_team", "away_team", "kickoff_utc",
        "kickoff_local", "kickoff_date", "kickoff_time", "sort_key",
        "state", "status_detail", "teams", "name",
    ),
    "broadcast": (
        "id", "league", "home_team", "away_team", "kickoff_utc",
        "kickoff_local", "sort_key", "state", "channels", "source",
        "stale", "provider_status", "time_unknown", "observed_at",
        "url", "url_kind", "http_headers",
    ),
}
CACHE_TTL_SECONDS = {"fixture": 180, "broadcast": 180}
STALE_CACHE_TTL_SECONDS = 900
MAX_PROVIDER_WORKERS = 6
class SourceCollection:
    """Records and per-provider diagnostics returned by one collection run."""
    def __init__(self, records=None, diagnostics=None):
        self.records = list(records or [])
        self.diagnostics = list(diagnostics or [])
class EventSourceRegistry:
    """Register independent metadata providers behind one collection contract.
    Slow providers run concurrently and fail independently. Results for the
    same provider/type/context are reused for a short TTL; cached objects are
    copied so callers cannot mutate the registry's snapshot.
    """
    def __init__(self, circuit_breaker=None):
        self._providers = {}
        self.circuit_breaker = circuit_breaker or SourceCircuitBreaker()
        self._cache = {}
        self._cache_lock = RLock()
        self._inflight = {}
    def register(self, source_id, record_type, fetcher, enabled=True, source_url=''):
        source_id = str(source_id or "").strip().casefold()
        if not source_id:
            raise ValueError("El identificador de la fuente no puede estar vacío.")
        if record_type not in _RECORD_FIELDS:
            raise ValueError("Tipo de registro no admitido: {}".format(record_type))
        if not callable(fetcher):
            raise TypeError("El proveedor debe ser invocable.")
        if source_id in self._providers:
            raise ValueError("Fuente ya registrada: {}".format(source_id))
        self._providers[source_id] = {
            "record_type": record_type,
            "fetcher": fetcher,
            "enabled": bool(enabled),
            "source_url": str(source_url or ""),
        }

    @staticmethod
    def _normalize(source_id, record_type, row):
        if not isinstance(row, dict):
            return None
        record = {
            key: row[key]
            for key in _RECORD_FIELDS[record_type]
            if key in row
        }
        record["provider_id"] = source_id
        record["record_type"] = record_type
        if record_type == "broadcast":
            channels = []
            seen = set()
            for value in record.get("channels") or []:
                label = str(value or "").strip()
                key = label.casefold()
                if label and key not in seen:
                    seen.add(key)
                    channels.append(label)
            record["channels"] = channels
        if record_type == "fixture":
            record["teams"] = list(record.get("teams") or [
                value for value in (
                    record.get("home_team"), record.get("away_team")
                ) if value
            ])
        return record

    @staticmethod
    def _cache_key(source_id, record_type, context):
        signature = json.dumps(context, sort_keys=True, default=str, separators=(",", ":"))
        return source_id, record_type, signature

    def _collect_provider(self, source_id, provider, context):
        record_type = provider["record_type"]
        cache_key = self._cache_key(source_id, record_type, context)
        now = time.monotonic()
        ttl = CACHE_TTL_SECONDS[record_type]
        with self._cache_lock:
            cached = self._cache.get(cache_key)
            if cached and now - cached["timestamp"] < ttl:
                records = copy.deepcopy(cached["records"])
                diagnostic = dict(cached["diagnostic"])
                diagnostic.update(status="cached", elapsed_ms=0)
                return records, diagnostic
            pending = self._inflight.get(cache_key)
            if pending is None:
                pending = Event()
                self._inflight[cache_key] = pending
                is_owner = True
            else:
                is_owner = False

        if not is_owner:
            pending.wait()
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and time.monotonic() - cached["timestamp"] < ttl:
                    records = copy.deepcopy(cached["records"])
                    diagnostic = dict(cached["diagnostic"])
                    diagnostic.update(status="cached", elapsed_ms=0)
                    return records, diagnostic

        started = time.monotonic()
        try:
            rows, diagnostic = fetch_with_circuit_breaker(
                source_id, provider["fetcher"], context,
                breaker=self.circuit_breaker,
                source_url=provider.get("source_url", ""),
            )
            if diagnostic["status"] in ("cooldown", "dns_error", "conn_reset",
                                         "timeout", "http_error", "parse_error"):
                diagnostic["elapsed_ms"] = int((time.monotonic() - started) * 1000)
                if cached and time.monotonic() - cached["timestamp"] <= STALE_CACHE_TTL_SECONDS:
                    stale = copy.deepcopy(cached["records"])
                    diagnostic.update(received=len(stale), accepted=len(stale), stale=True)
                    return stale, diagnostic
                return [], diagnostic
            normalized = [
                self._normalize(source_id, record_type, row)
                for row in rows
            ]
            normalized = [row for row in normalized if row is not None]
            diagnostic.update({
                "received": len(rows),
                "accepted": len(normalized),
                "elapsed_ms": int((time.monotonic() - started) * 1000),
                "error": "",
            })
            with self._cache_lock:
                self._cache[cache_key] = {
                    "timestamp": time.monotonic(),
                    "records": copy.deepcopy(normalized),
                    "diagnostic": dict(diagnostic),
                }
            return normalized, diagnostic
        except Exception as exc:
            return [], {
                "provider_id": source_id,
                "status": "parse_error",
                "received": 0,
                "accepted": 0,
                "elapsed_ms": int((time.monotonic() - started) * 1000),
                "error": str(exc)[:500],
                "error_type": type(exc).__name__,
            }
        finally:
            with self._cache_lock:
                self._inflight.pop(cache_key, None)
                pending.set()

    def collect(self, record_type, **context):
        if record_type not in _RECORD_FIELDS:
            raise ValueError("Tipo de registro no admitido: {}".format(record_type))

        records = []
        diagnostics = []
        active = []
        for source_id, provider in self._providers.items():
            if provider["record_type"] != record_type:
                continue
            if provider["enabled"]:
                active.append((source_id, provider))
            else:
                diagnostics.append({
                    "provider_id": source_id,
                    "status": "disabled",
                    "received": 0,
                    "accepted": 0,
                    "elapsed_ms": 0,
                    "error": "",
                })

        if active:
            workers = min(MAX_PROVIDER_WORKERS, len(active))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {
                    pool.submit(self._collect_provider, source_id, provider, context): source_id
                    for source_id, provider in active
                }
                for future in as_completed(futures):
                    try:
                        provider_records, diagnostic = future.result()
                    except Exception as exc:
                        # Keep a broken provider isolated even if a future
                        # escapes its own fetch/normalization error handler.
                        provider_records = []
                        diagnostic = {
                            "provider_id": futures[future],
                            "status": "error",
                            "received": 0,
                            "accepted": 0,
                            "elapsed_ms": 0,
                            "error": str(exc)[:500],
                        }
                    records.extend(provider_records)
                    diagnostics.append(diagnostic)

        return SourceCollection(records, diagnostics)

def create_event_source_registry(
    fixture_fetcher=None, broadcast_fetcher=None, independent_broadcast_fetcher=None,
    cache_dir=None,
):
    """Build the default metadata registry without coupling callers to providers.

    Fetchers are injectable for tests. The default imports are intentionally
    local so importing this module does not trigger provider/network setup.
    """
    if fixture_fetcher is None:
        from resources.lib.match_schedule import fetch_upcoming_matches
        fixture_fetcher = fetch_upcoming_matches
    if broadcast_fetcher is None:
        from resources.lib.broadcast_schedule import fetch_spanish_broadcasts
        broadcast_fetcher = fetch_spanish_broadcasts

    state_path = os.path.join(cache_dir, "source_circuit_breaker.json") if cache_dir else None
    registry = EventSourceRegistry(SourceCircuitBreaker(state_path=state_path))
    registry.register(
        "espn_fixtures", "fixture", fixture_fetcher,
        source_url="https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard",
    )
    registry.register(
        "tvevents_broadcasts", "broadcast", broadcast_fetcher,
        source_url="https://tvevents.org/api/v1/matches?sport=soccer&limit=250",
    )
    if independent_broadcast_fetcher is None:
        from resources.lib.daddylive_schedule import fetch_daddylive_broadcasts
        independent_broadcast_fetcher = fetch_daddylive_broadcasts
    registry.register(
        "daddylive_schedule", "broadcast", independent_broadcast_fetcher,
        source_url="https://thedaddy.li/",
    )
    return registry

def log_source_diagnostics(collection, logger, info_level=None, warning_level=None):
    """Write one concise log entry per provider in a SourceCollection."""
    for diagnostic in collection.diagnostics:
        message = "Fuente {}: estado={}, recibidos={}, aceptados={}, {} ms".format(
            diagnostic["provider_id"],
            diagnostic["status"],
            diagnostic["received"],
            diagnostic["accepted"],
            diagnostic["elapsed_ms"],
        )
        if diagnostic.get("source_url"):
            message += " · URL: {}".format(diagnostic["source_url"])
        if diagnostic.get("error_type"):
            message += " · excepción: {}".format(diagnostic["error_type"])
        if diagnostic.get("last_failure"):
            message += " · fallo: {}".format(
                time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(diagnostic["last_failure"]))
            )
        if diagnostic.get("error"):
            message += " · " + diagnostic["error"]
        status = diagnostic["status"]
        try:
            import xbmc
            error_level = getattr(xbmc, "LOGERROR", warning_level)
        except ImportError:
            error_level = warning_level
        level = (
            error_level if status in ("dns_error", "conn_reset")
            else warning_level
            if status in (
                "timeout", "http_error", "parse_error", "cooldown",
                "rate_limited",
            )
            else info_level
        )
        if level is None:
            logger(message)
        else:
            logger(message, level)
