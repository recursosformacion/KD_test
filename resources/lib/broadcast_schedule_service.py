# -*- coding: utf-8 -*-
"""Application service for scheduled broadcaster metadata."""


def load_broadcast_schedule(
    source_registry,
    cache_dir,
    timeout=10,
    team_filter="",
    logger=None,
    info_level=None,
    warning_level=None,
):
    """Fetch broadcaster metadata and retain future announcements.

    This service handles schedule metadata only. It does not resolve or return
    media URLs and does not make a channel announcement playable.
    """
    import os

    from resources.lib.broadcast_schedule import retain_future_broadcasts
    from resources.lib.event_sources import log_source_diagnostics

    broadcast_cache = os.path.join(cache_dir, "spanish_broadcasts.json")
    collection = source_registry.collect(
        "broadcast",
        cache_path=broadcast_cache,
        timeout=timeout,
        team_filter=team_filter,
        include_all_channels=True,
    )
    broadcasts = collection.records
    if logger is not None:
        log_source_diagnostics(collection, logger, info_level, warning_level)

    scheduled_cache = os.path.join(cache_dir, "scheduled_broadcasts.json")
    scheduled = retain_future_broadcasts(
        broadcasts,
        cache_path=scheduled_cache,
    )
    return broadcasts, scheduled
