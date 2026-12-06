# -*- coding: utf-8 -*-
"""Application service for loading and selecting the football fixture schedule."""


def load_fixture_schedule(
    source_registry,
    team_filter="",
    team_only=False,
    club="",
    today_only=False,
    match_id="",
    cache_dir=None,
    logger=None,
    info_level=None,
    warning_level=None,
):
    """Fetch fixtures, apply local filters and resolve an optional fixture ID.

    The complete fixture set is fetched before resolving match_id so that the
    detail view is independent of the current-day filter. Provider diagnostics
    are sent to the injected logger when one is supplied.
    """
    from resources.lib.event_sources import log_source_diagnostics
    from resources.lib.match_schedule import matches_on_local_date, team_name_matches_filter

    collection = source_registry.collect(
        "fixture",
        # Fetch the complete provider snapshot. Filtering belongs below so
        # different team searches can reuse the same cache entry.
        team_filter="",
        timeout=10,
        cache_dir=cache_dir,
    )
    matches = collection.records
    if team_filter and not match_id:
        matches = [
            match for match in matches
            if (
                team_name_matches_filter(match.get("home_team") or "", team_filter)
                or team_name_matches_filter(match.get("away_team") or "", team_filter)
                or any(
                    team_name_matches_filter(team, team_filter)
                    for team in match.get("teams") or []
                )
            )
        ]
    if logger is not None:
        log_source_diagnostics(collection, logger, info_level, warning_level)

    if team_only and not match_id:
        matches = [
            match for match in matches
            if any(
                team_name_matches_filter(name, club)
                for name in (
                    match.get("home_team") or "",
                    match.get("away_team") or "",
                )
                if name
            )
        ]

    selected_match = None
    if match_id:
        selected_match = next(
            (
                row for row in matches
                if str(row.get("id") or "") == str(match_id)
            ),
            None,
        )
        matches = [selected_match] if selected_match is not None else []
    elif today_only:
        matches = matches_on_local_date(matches)

    return matches, selected_match
