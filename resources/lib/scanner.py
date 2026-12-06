# -*- coding: utf-8 -*-
"""Compatibility facade for the split scan workflow modules."""

from resources.lib.scan_discovery import (
    DEFAULT_MAX_DISCOVERY_DEPTH,
    DEFAULT_MAX_RESOLVE_PER_SCAN,
    _register_new_candidates,
    resolve_discovered_references,
)
from resources.lib.scan_export import (
    DEFAULT_GROUP_ORDER,
    _cached_catalog_m3u_entries,
    order_m3u_entries,
    rank_entries,
)
from resources.lib.scan_runner import (
    DEFAULT_MAX_CHANNELS_PER_SCAN,
    DEFAULT_MAX_MESSAGES_PER_CHANNEL,
    run_scan,
)

__all__ = [
    "DEFAULT_MAX_CHANNELS_PER_SCAN",
    "DEFAULT_MAX_DISCOVERY_DEPTH",
    "DEFAULT_MAX_RESOLVE_PER_SCAN",
    "DEFAULT_MAX_MESSAGES_PER_CHANNEL",
    "_register_new_candidates",
    "rank_entries",
    "resolve_discovered_references",
    "DEFAULT_GROUP_ORDER",
    "order_m3u_entries",
    "_cached_catalog_m3u_entries",
    "run_scan",
]
