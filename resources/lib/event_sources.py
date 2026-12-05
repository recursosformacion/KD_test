# -*- coding: utf-8 -*-
"""Common registry for football fixture and broadcaster-metadata providers.

This layer deliberately carries event metadata only. It never imports, resolves,
validates or exposes media/playback URLs.
"""
import time


_RECORD_FIELDS = {
    "fixture": (
        "id", "league", "home_team", "away_team", "kickoff_utc",
        "kickoff_local", "kickoff_date", "kickoff_time", "sort_key",
        "state", "status_detail", "teams", "name",
    ),
    "broadcast": (
        "id", "league", "home_team", "away_team", "kickoff_utc",
        "kickoff_local", "sort_key", "state", "channels", "source",
        "stale",
    ),
}


class SourceCollection:
    """Records and per-provider diagnostics returned by one collection run."""

    def __init__(self, records=None, diagnostics=None):
        self.records = list(records or [])
        self.diagnostics = list(diagnostics or [])


class EventSourceRegistry:
    """Register independent providers under a shared event-metadata contract.

    A provider is a callable accepting keyword arguments and returning an
    iterable of dictionaries. Failures are isolated: one unavailable provider
    does not prevent other providers from contributing records.
    """

    def __init__(self):
        self._providers = {}

    def register(self, source_id, record_type, fetcher, enabled=True):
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

    def collect(self, record_type, **context):
        if record_type not in _RECORD_FIELDS:
            raise ValueError("Tipo de registro no admitido: {}".format(record_type))

        records = []
        diagnostics = []
        for source_id, provider in self._providers.items():
            if provider["record_type"] != record_type:
                continue
            if not provider["enabled"]:
                diagnostics.append({
                    "provider_id": source_id,
                    "status": "disabled",
                    "received": 0,
                    "accepted": 0,
                    "elapsed_ms": 0,
                    "error": "",
                })
                continue

            started = time.monotonic()
            try:
                rows = provider["fetcher"](**context) or []
                rows = list(rows)
                normalized = [
                    self._normalize(source_id, record_type, row)
                    for row in rows
                ]
                normalized = [row for row in normalized if row is not None]
                records.extend(normalized)
                diagnostics.append({
                    "provider_id": source_id,
                    "status": "ok" if normalized else "empty",
                    "received": len(rows),
                    "accepted": len(normalized),
                    "elapsed_ms": int((time.monotonic() - started) * 1000),
                    "error": "",
                })
            except Exception as exc:
                diagnostics.append({
                    "provider_id": source_id,
                    "status": "error",
                    "received": 0,
                    "accepted": 0,
                    "elapsed_ms": int((time.monotonic() - started) * 1000),
                    "error": str(exc)[:500],
                })
        return SourceCollection(records, diagnostics)



def create_event_source_registry(fixture_fetcher=None, broadcast_fetcher=None):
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

    registry = EventSourceRegistry()
    registry.register("espn_fixtures", "fixture", fixture_fetcher)
    registry.register("tvevents_broadcasts", "broadcast", broadcast_fetcher)
    return registry


def log_source_diagnostics(collection, logger, info_level=None, warning_level=None):
    """Write one concise log entry per provider in a SourceCollection."""
    for diagnostic in collection.diagnostics:
        message = "Fuente {}: estado={}, recibidos={}, aceptados={}, {} ms{}".format(
            diagnostic["provider_id"],
            diagnostic["status"],
            diagnostic["received"],
            diagnostic["accepted"],
            diagnostic["elapsed_ms"],
            " · " + diagnostic["error"] if diagnostic["error"] else "",
        )
        level = (
            warning_level
            if diagnostic["status"] == "error"
            else info_level
        )
        if level is None:
            logger(message)
        else:
            logger(message, level)
