# -*- coding: utf-8 -*-
"""Match schedule controller: fixture loading, discovery and rendering."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


def show_match_schedule(team_only=False, match_id="", unmatched_only=False, today_only=False):
    import os
    from resources.lib.match_schedule_ui import add_fixture_items
    from resources.lib.event_sources import create_event_source_registry
    from resources.lib.match_schedule_service import load_fixture_schedule
    from resources.lib.match_detail_discovery import load_match_detail_candidates, configure as configure_discovery
    from resources.lib.match_detail_ui import render_match_detail, configure as configure_ui

    config = load_config(ADDON)
    club = config.get("football_club") or "FC Barcelona"
    team_filter = club if team_only else ""
    progress = xbmcgui.DialogProgress()
    initial_message = (
        "Cargando el partido seleccionado…"
        if match_id else "Comprobando partidos con emisiones disponibles…"
    )
    progress.create("MatchFinder", initial_message)
    try:
        source_registry = create_event_source_registry(
            cache_dir=os.path.dirname(config["channel_db_path"])
        )
        matches, selected_match = load_fixture_schedule(
            source_registry,
            team_filter=team_filter,
            team_only=team_only,
            club=club,
            today_only=today_only,
            match_id=match_id,
            cache_dir=os.path.dirname(config["channel_db_path"]),
            logger=log,
            info_level=xbmc.LOGINFO,
            warning_level=xbmc.LOGWARNING,
        )
        if match_id:
            if selected_match is None:
                notify("El partido ya no aparece en la agenda actual. Actualiza la lista.")
                xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
                return
            home = selected_match.get("home_team") or "Local"
            away = selected_match.get("away_team") or "Visitante"
            progress.update(5, "Buscando emisiones para {} - {}…".format(home, away))
            if not team_only:
                team_filter = home

        if not match_id and not unmatched_only:
            xbmcplugin.setContent(HANDLE, "videos")
            add_fixture_items(
                matches,
                xbmcgui=xbmcgui,
                xbmcplugin=xbmcplugin,
                handle=HANDLE,
                action_url=action_url,
                team_only=team_only,
                today_only=today_only,
                add_item=add_item,
            )
            xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
            return

        configure_discovery(globals())
        data = load_match_detail_candidates(
            source_registry, matches, config, team_filter
        )
    finally:
        progress.close()

    configure_ui(globals())
    render_match_detail(
        matches, selected_match, match_id, team_only, today_only, unmatched_only, data
    )



def show_source_diagnostics():
    """Display persisted metadata-provider health without making network calls."""
    import os
    from datetime import datetime
    from resources.lib.event_sources import create_event_source_registry

    config = load_config(ADDON)
    cache_dir = os.path.dirname(config["channel_db_path"])
    registry = create_event_source_registry(cache_dir=cache_dir)
    rows = registry.circuit_breaker.snapshot()
    if not rows:
        message = "Todavía no hay diagnósticos guardados. Abre la agenda para consultar las fuentes."
    else:
        lines = [
            "FUENTE | ESTADO | FALLOS | ÚLTIMO INTENTO | ÚLTIMO ÉXITO | REINTENTO",
            "-" * 88,
        ]
        for row in rows:
            def stamp(value):
                try:
                    return datetime.fromtimestamp(float(value)).strftime("%d/%m %H:%M")
                except (TypeError, ValueError, OSError, OverflowError):
                    return "—"
            remaining = int(row.get("cooldown_remaining") or 0)
            retry = "{} min".format(max(1, (remaining + 59) // 60)) if remaining else "ahora"
            lines.append("{} | {} | {} | {} | {} | {}".format(
                row["provider_id"], row["status"], row["consecutive_failures"],
                stamp(row.get("last_attempt")), stamp(row.get("last_success")), retry,
            ))
            if row.get("source_url"):
                lines.append("  URL: {}".format(row["source_url"]))
            if row.get("error_type"):
                lines.append("  Excepción: {}".format(row["error_type"]))
            if row.get("error"):
                lines.append("  Error: {}".format(row["error"][:180]))
        message = "\n".join(lines)
    xbmcgui.Dialog().textviewer("Diagnóstico de fuentes", message)
