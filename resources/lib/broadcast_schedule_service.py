# -*- coding: utf-8 -*-
"""Application service for scheduled broadcaster metadata."""


def _fill_missing_kickoff(rows, fixtures):
    """Borrow kickoff identity from an ESPN fixture for metadata-only rows.

    The DaddyLive mirror publishes opponents and channels but no kickoff time.
    Associating by both team names lets the existing schedule view show the
    announcement at the correct fixture without inventing a time.
    """
    if not fixtures:
        return list(rows or [])
    from resources.lib.match_schedule import broadcast_matches_event

    enriched = []
    for row in rows or []:
        item = dict(row)
        if not item.get("kickoff_utc"):
            fixture = next(
                (candidate for candidate in fixtures
                 if broadcast_matches_event(item, candidate)),
                None,
            )
            if fixture:
                item["kickoff_utc"] = fixture.get("kickoff_utc", "")
                item["kickoff_local"] = fixture.get("kickoff_local", "")
                item["sort_key"] = fixture.get("sort_key", 0)
                item["league"] = item.get("league") or fixture.get("league", "")
        enriched.append(item)
    return enriched


def load_broadcast_schedule(
    source_registry,
    cache_dir,
    timeout=10,
    team_filter="",
    fixtures=None,
    logger=None,
    info_level=None,
    warning_level=None,
):
    """Fetch broadcaster metadata and retain future announcements.

    This service handles schedule metadata only. It does not resolve or return
    media URLs and does not make a channel announcement playable.
    """
    import os

    from resources.lib.broadcast_schedule import (
        _team_filter_matches,
        retain_future_broadcasts,
    )
    from resources.lib.event_sources import log_source_diagnostics

    broadcast_cache = os.path.join(cache_dir, "spanish_broadcasts.json")
    collection = source_registry.collect(
        "broadcast",
        cache_path=broadcast_cache,
        timeout=timeout,
        # Keep the provider request identical across club detail views; filter
        # the cached complete response locally after collection.
        team_filter="",
        include_all_channels=True,
    )
    all_broadcasts = _fill_missing_kickoff(collection.records, fixtures)
    broadcasts = all_broadcasts
    if team_filter:
        broadcasts = [
            row for row in all_broadcasts
            if (
                _team_filter_matches(row.get("home_team") or "", team_filter)
                or _team_filter_matches(row.get("away_team") or "", team_filter)
            )
        ]
    if logger is not None:
        log_source_diagnostics(collection, logger, info_level, warning_level)

    scheduled_cache = os.path.join(cache_dir, "scheduled_broadcasts.json")
    scheduled = retain_future_broadcasts(
        all_broadcasts,
        cache_path=scheduled_cache,
    )
    return broadcasts, scheduled



def fixture_schedule_key(row):
    """Stable identity for a scheduled fixture, independent of provider IDs."""
    return (
        str(row.get("home_team") or "").strip().casefold(),
        str(row.get("away_team") or "").strip().casefold(),
        str(row.get("kickoff_utc") or "").strip(),
    )


def _same_fixture_teams(row, match):
    if not match:
        return False

    def pair(item):
        return (
            str(item.get("home_team") or "").strip().casefold(),
            str(item.get("away_team") or "").strip().casefold(),
        )

    row_teams = pair(row)
    match_teams = pair(match)
    return row_teams == match_teams or row_teams == match_teams[::-1]


def filter_visible_scheduled_broadcasts(
    scheduled, playable_groups=(), unverified_groups=(), selected_match=None,
):
    """Return schedule announcements not already represented in a match detail.

    Announcements are hidden when the same fixture already has a verified or
    unverified candidate row. An optional selected_match narrows the result to
    one fixture. No URLs are inspected or modified here.
    """
    visible_states = {"scheduled", "precheck", "awaiting_stream"}
    playable_keys = {
        fixture_schedule_key(match)
        for match, _sources in (playable_groups or [])
    }
    unverified_keys = {
        fixture_schedule_key(match)
        for match, _sources in (unverified_groups or [])
    }
    selected_key = fixture_schedule_key(selected_match) if selected_match else None

    return [
        row for row in (scheduled or [])
        if row.get("schedule_state") in visible_states
        and fixture_schedule_key(row) not in playable_keys
        and fixture_schedule_key(row) not in unverified_keys
        and (
            selected_key is None
            or fixture_schedule_key(row) == selected_key
            or (row.get("time_unknown") and _same_fixture_teams(row, selected_match))
        )
    ]
