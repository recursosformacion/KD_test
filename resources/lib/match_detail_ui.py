# -*- coding: utf-8 -*-
"""Render match details and their associated candidate sources."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


def render_match_detail(matches, selected_match, match_id, team_only, today_only,
                        unmatched_only, data):
    from resources.lib.match_schedule_ui import (
        add_scheduled_broadcast_items,
        add_linear_source_items,
        add_unmatched_source_items,
        add_unverified_source_items,
        add_verified_source_items,
    )
    from resources.lib.event_sources import create_event_source_registry
    from resources.lib.broadcast_schedule import is_spanish_channel
    from resources.lib.broadcast_schedule_service import filter_visible_scheduled_broadcasts
    from resources.lib.official_broadcasters import official_broadcaster_page
    from resources.lib.match_schedule import candidates_without_event_match

    grouped = data["grouped"]
    unverified_grouped = data["unverified_grouped"]
    linear_candidates = data["linear_candidates"]
    scheduled_broadcasts = data["scheduled_broadcasts"]
    external_candidates = data["external_candidates"]

    
    xbmcplugin.setContent(HANDLE, "videos")
    
    # Keep schedule-only announcements separate from candidate rows already shown.
    visible_scheduled = filter_visible_scheduled_broadcasts(
        scheduled_broadcasts,
        playable_groups=grouped,
        unverified_groups=unverified_grouped,
        selected_match=selected_match if match_id else None,
    )
    
    linear_grouped = []
    for match in matches:
        rows = [
            row for row in linear_candidates
            if str(row.get("event_id") or "") == str(match.get("id") or "")
            and match.get("state") == "in"
        ]
        if rows:
            linear_grouped.append((match, rows))
    
    # First screen: one folder per fixture, never one row per channel.
    # This keeps match identity separate from the channels announced for it.
    if unmatched_only:
        # Keep feeds that cannot be tied to a fixture in their own screen.
        # They must never leak into an individual match's channel detail.
        unmatched = candidates_without_event_match(external_candidates, matches)
        add_unmatched_source_items(
            unmatched, xbmcgui=xbmcgui, xbmcplugin=xbmcplugin,
            handle=HANDLE, action_url=action_url,
        )
        if not unmatched:
            add_item("No hay fuentes externas sin asociar.", action_url("schedule"), is_folder=False)
        xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
        return
    
    grouped = [(match, sources) for match, sources in grouped
               if str(match.get("id") or "") == str(match_id)]
    unverified_grouped = [(match, sources) for match, sources in unverified_grouped
                          if str(match.get("id") or "") == str(match_id)]
    linear_grouped = [(match, sources) for match, sources in linear_grouped
                      if str(match.get("id") or "") == str(match_id)]
    
    if not grouped and not unverified_grouped and not visible_scheduled and not linear_grouped:
        add_item(
            "No se han encontrado canales ni enlaces anunciados para este partido.",
            action_url(
                "schedule",
                team="1" if team_only else "",
                today="1" if today_only else "",
            ),
            is_folder=False,
        )
        xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
        return
    
    add_scheduled_broadcast_items(
        visible_scheduled,
        xbmcgui=xbmcgui,
        xbmcplugin=xbmcplugin,
        handle=HANDLE,
        action_url=action_url,
        official_broadcaster_page=official_broadcaster_page,
        is_spanish_channel=is_spanish_channel,
        team_only=team_only,
        today_only=today_only,
    )
    
    # Los canales lineales se ofrecen como canales, nunca como streams propios del partido.
    add_linear_source_items(
        linear_grouped, xbmcgui=xbmcgui, xbmcplugin=xbmcplugin,
        handle=HANDLE, action_url=action_url,
        show_source_urls=MATCH_SOURCE_URLS_VISIBLE,
    )
    
    add_unverified_source_items(
        unverified_grouped, xbmcgui=xbmcgui, xbmcplugin=xbmcplugin,
        handle=HANDLE, action_url=action_url,
    )
    
    add_verified_source_items(
        grouped, xbmcgui=xbmcgui, xbmcplugin=xbmcplugin,
        handle=HANDLE, action_url=action_url,
        show_source_urls=MATCH_SOURCE_URLS_VISIBLE,
    )
    
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
