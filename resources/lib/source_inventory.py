# -*- coding: utf-8 -*-
"""Neutral candidate inventory for future metadata-provider evaluation.

This catalogue records discovery leads only. It does not assert availability,
integrate playback, or make any authorization decision.
"""

_CANDIDATES = (
    {"name": "HUPU.US", "entity_type": "domain", "host": "hupu.us", "priority": "normal"},
    {"name": "Streamed", "entity_type": "service", "host": "", "priority": "normal"},
    {
        "name": "reddi.soccerstreams.net",
        "entity_type": "domain",
        "host": "reddi.soccerstreams.net",
        "priority": "normal",
    },
    {"name": "Sparkle", "entity_type": "addon", "host": "", "priority": "normal"},
    {"name": "Rising Tides", "entity_type": "addon", "host": "", "priority": "normal"},
)


def list_candidate_sources(health_rows=None):
    """Return neutral candidate leads, enriched only by observed host health."""
    health_by_host = {
        str(row.get("source_host") or "").casefold(): row
        for row in (health_rows or [])
        if row.get("cooldown_scope") == "host" and row.get("source_host")
    }
    result = []
    for candidate in _CANDIDATES:
        row = dict(candidate)
        health = health_by_host.get(str(row.get("host") or "").casefold())
        row.update({
            "availability_status": health.get("status", "unverified") if health else "unverified",
            "last_checked": health.get("last_attempt", 0) if health else 0,
            "consecutive_failures": health.get("consecutive_failures", 0) if health else 0,
            "metadata_quality": "unknown",
        })
        result.append(row)
    return result
