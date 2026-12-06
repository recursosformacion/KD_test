# -*- coding: utf-8 -*-
"""Neutral candidate inventory for future metadata-provider evaluation.

This catalogue records discovery leads only. It does not assert availability,
integrate playback, or make any authorization decision.
"""

_CANDIDATES = (
    {
        "name": "HUPU.US",
        "entity_type": "domain",
        "host": "hupu.us",
        "priority": "normal",
    },
    {
        "name": "Streamed",
        "entity_type": "service",
        "host": "",
        "priority": "normal",
    },
    {
        "name": "reddi.soccerstreams.net",
        "entity_type": "domain",
        "host": "reddi.soccerstreams.net",
        "priority": "normal",
    },
    {
        "name": "Sparkle",
        "entity_type": "addon",
        "host": "",
        "priority": "normal",
    },
    {
        "name": "Rising Tides",
        "entity_type": "addon",
        "host": "",
        "priority": "normal",
    },
)


def list_candidate_sources():
    """Return candidate leads with neutral, explicitly unverified health fields."""
    return [
        dict(
            candidate,
            availability_status="unverified",
            last_checked=0,
            consecutive_failures=0,
            metadata_quality="unknown",
        )
        for candidate in _CANDIDATES
    ]
