# -*- coding: utf-8 -*-
"""Discover and associate match-specific candidate sources."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


def load_match_detail_candidates(source_registry, matches, config, team_filter, broadcast_data=None):
    import os
    from resources.lib.match_schedule import (
        broadcast_matches_event,
        broadcast_stream_matches_event,
        matching_competition_candidates,
        matching_stream_candidates,
        matching_unverified_candidates,
    )
    from resources.lib.quality_checker import check_stream
    from resources.lib.sports_channel_catalog import (
        channel_names_match,
        channel_region_mismatch,
        fetch_sports_channels,
        is_direct_media_candidate_url,
        is_http_media_candidate_url,
    )
    from resources.lib.third_party_m3u import fetch_event_candidates
    from resources.lib.threecat_live import fetch_esport3_stream
    from resources.lib.watchfooty_api import fetch_watchfooty_candidates

    # Sources are tied to the event by TVEvents broadcaster metadata.
    # This includes public sports-channel feeds and previously verified candidates.
    candidates = []
    linear_candidates = []
    
    # TVEvents supplies the match-to-broadcaster association; CCMA's own API
    # supplies the actual Esport3 HLS URL. A channel name alone is never playable.
    # Fetch and persist TV guide metadata separately from playback handling.
    if broadcast_data is None:
        from resources.lib.broadcast_schedule_service import load_broadcast_schedule
        broadcasts, scheduled_broadcasts = load_broadcast_schedule(
            source_registry,
            cache_dir=os.path.dirname(config["channel_db_path"]),
            timeout=config.get("timeout", 10),
            team_filter=team_filter,
            logger=log,
            info_level=xbmc.LOGINFO,
            warning_level=xbmc.LOGWARNING,
        )
    else:
        broadcasts, scheduled_broadcasts = broadcast_data
    
    esport3_matches = []
    for broadcast in broadcasts:
        channel_names = broadcast.get("channels") or []
        if not any("esport3" in str(name).casefold() for name in channel_names):
            continue
        match = next(
            (event for event in matches if broadcast_stream_matches_event(broadcast, event)),
            None,
        )
        if match and match not in esport3_matches:
            esport3_matches.append(match)
    
    if esport3_matches:
        try:
            live_url = fetch_esport3_stream(timeout=config.get("timeout", 10))
            checked = check_stream(live_url, timeout=config.get("timeout", 10))
            if checked.get("ok") and checked.get("availability") == "hls":
                for match in esport3_matches:
                    linear_candidates.append({
                        "title": "{} — Esport3".format(match.get("name") or "Partido"),
                        "source_channel": "3Cat Esport3",
                        "url": checked.get("url") or live_url,
                        "status": "active",
                        "availability": "hls",
                        "source_kind": "linear_channel",
                        "event_id": str(match.get("id") or ""),
                    })
            else:
                log("El HLS oficial de Esport3 no ha superado la comprobación: {}".format(
                    checked.get("error") or checked.get("availability")), xbmc.LOGWARNING)
        except Exception as exc:
            log("No se pudo resolver el directo oficial de Esport3: {}".format(exc), xbmc.LOGWARNING)
    
    # Expand beyond Esport3: TVEvents identifies the channel assigned to each
    # fixture; the public IPTV-org sports index supplies candidate channel feeds.
    # We only test feeds whose channel name matches that event's announced channel.
    sports_cache = os.path.join(
        os.path.dirname(config["channel_db_path"]),
        "sports_channels.m3u",
    )
    try:
        sports_channels = fetch_sports_channels(
            cache_path=sports_cache,
            timeout=config.get("timeout", 12),
        )
    except Exception as exc:
        sports_channels = []
        log("No se pudo consultar el catálogo público de canales deportivos: {}".format(
            exc), xbmc.LOGWARNING)
    
    checked_urls = {str(item.get("url") or "").casefold() for item in candidates}
    repo = repository()
    for broadcast in broadcasts:
        match = next(
            (event for event in matches if broadcast_matches_event(broadcast, event)),
            None,
        )
        if not match or not broadcast_stream_matches_event(broadcast, match):
            # A linear channel is not a match-specific stream before kickoff.
            # Keep the announcement scheduled until the match is actually live.
            continue
        for announced_channel in broadcast.get("channels") or []:
            matches_for_channel = [
                row for row in sports_channels
                if channel_names_match(announced_channel, row.get("name"))
                and is_direct_media_candidate_url(row.get("url"))
            ]
            for channel in matches_for_channel[:6]:
                url = str(channel.get("url") or "").strip()
                if not url or url.casefold() in checked_urls:
                    continue
                checked_urls.add(url.casefold())
                title = "{} — {}".format(
                    match.get("name") or "{} - {}".format(
                        match.get("home_team") or "", match.get("away_team") or ""
                    ),
                    channel.get("name") or announced_channel,
                )
                linear_candidates.append({
                    "title": title,
                    "source_channel": "iptv-org · {}".format(channel.get("name") or announced_channel),
                    "url": url,
                    "status": "pending",
                    "availability": "unknown",
                    "http_headers": channel.get("http_headers") or {},
                    "source_kind": "linear_channel",
                    "event_id": str(match.get("id") or ""),
                    "region_mismatch": channel_region_mismatch(
                        announced_channel, channel.get("name")
                    ),
                })
    
    # Reuse previously verified discoveries without probing them again on
    # every visit. Candidate discovery is a listing operation: the selected
    # URL is checked once, immediately before playback, by play_stream_candidate().
    # This avoids serial HEAD/GET requests blocking the match detail screen.
    try:
        saved_candidates = repo.list_stream_candidates(
            category="FUTBOL", status="active", limit=2000
        )
        playback_candidates = [
            item for item in saved_candidates
            if is_http_media_candidate_url(item.get("url"))
        ]
        for match in matches:
            for saved in matching_stream_candidates(match, playback_candidates):
                url = str(saved.get("url") or "").strip()
                if not url or url.casefold() in checked_urls:
                    continue
                checked_urls.add(url.casefold())
                candidates.append({
                    "title": saved.get("title") or "",
                    "source_channel": saved.get("source_channel") or "",
                    "url": url,
                    "status": "active",
                    "availability": saved.get("availability") or "hls",
                })
    except Exception as exc:
        log("No se pudieron recuperar las fuentes de fútbol guardadas: {}".format(
            exc), xbmc.LOGWARNING)
    
    grouped = []
    unverified_grouped = []
    try:
        pending_candidates = repo.list_stream_candidates(
            category="FUTBOL", status="pending", limit=2000
        )
    except Exception as exc:
        pending_candidates = []
        log("No se pudieron recuperar las fuentes candidatas no verificadas: {}".format(
            exc), xbmc.LOGWARNING)
    
    # Import event-specific candidates from an independently maintained M3U.
    # This is metadata ingestion only: no URL is probed until the user selects it.
    external_candidates = []
    external_playlist_url = config.get("third_party_events_url", "").strip()
    if external_playlist_url:
        try:
            external_cache = os.path.join(
                os.path.dirname(config["channel_db_path"]),
                "third_party_football_events.m3u8",
            )
            external_candidates = fetch_event_candidates(
                external_playlist_url,
                cache_path=external_cache,
                timeout=config.get("timeout", 10),
            )
            known_rows = repo.list_stream_candidates(
                category="FUTBOL", limit=2000
            )
            known_urls = {
                str(row.get("url") or "").casefold()
                for row in known_rows
                if row.get("status") in ("active", "disabled")
            }
            external_candidates = [
                row for row in external_candidates
                if str(row.get("url") or "").casefold() not in known_urls
            ]
            log("Lista externa: {} candidatos de fútbol importados sin verificar.".format(
                len(external_candidates)), xbmc.LOGINFO)
        except Exception as exc:
            log("No se pudo importar la lista externa de fútbol: {}".format(
                exc), xbmc.LOGWARNING)
    pending_candidates.extend(external_candidates)
    
    # WatchFooty publishes event metadata and player/embed URLs. Keep them
    # pending and amber: its documented stream URLs are not assumed to be HLS.
    try:
        watchfooty_cache = os.path.join(
            os.path.dirname(config["channel_db_path"]),
            "watchfooty_matches.json",
        )
        # WatchFooty's default endpoint covers only a rolling 24-hour
        # window. Ask explicitly for every UTC fixture date in the ESPN agenda.
        watchfooty_dates = sorted({
            str(match.get("kickoff_utc") or "")[:10]
            for match in matches
            if len(str(match.get("kickoff_utc") or "")) >= 10
        })
        watchfooty_candidates = fetch_watchfooty_candidates(
            cache_path=watchfooty_cache,
            timeout=config.get("timeout", 10),
            dates=watchfooty_dates,
        )
        known_candidate_urls = {
            str(row.get("url") or "").casefold()
            for row in pending_candidates
        }
        pending_candidates.extend(
            row for row in watchfooty_candidates
            if str(row.get("url") or "").casefold() not in known_candidate_urls
        )
        log("WatchFooty: {} candidatos de evento importados como páginas externas pendientes.".format(
            len(watchfooty_candidates)), xbmc.LOGINFO)
    except Exception as exc:
        log("No se pudo consultar WatchFooty: {}".format(exc), xbmc.LOGWARNING)
    
    from resources.lib.source_health import source_preference

    health_path = os.path.join(
        os.path.dirname(config["channel_db_path"]), "source_health.json"
    )
    linear_candidates.sort(
        key=lambda row: source_preference(health_path, row.get("url"))
    )
    for match in matches:
        sources = matching_stream_candidates(match, candidates)
        if sources:
            grouped.append((match, sources))
        unverified = matching_unverified_candidates(match, pending_candidates)
        generic = matching_competition_candidates(match, pending_candidates)
        if generic:
            seen_urls = {str(item.get("url") or "").casefold() for item in unverified}
            unverified.extend(
                item for item in generic
                if str(item.get("url") or "").casefold() not in seen_urls
            )
        if unverified:
            unverified.sort(
                key=lambda row: source_preference(health_path, row.get("url"))
            )
            unverified_grouped.append((match, unverified))
    return {
        "grouped": grouped,
        "unverified_grouped": unverified_grouped,
        "linear_candidates": linear_candidates,
        "scheduled_broadcasts": scheduled_broadcasts,
        "external_candidates": external_candidates,
    }
