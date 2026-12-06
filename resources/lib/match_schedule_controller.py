# -*- coding: utf-8 -*-
"""Match schedule controller: fixture loading, discovery and rendering."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


def _run_metadata_task(progress, task):
    """Run metadata I/O off the Kodi plugin thread while keeping progress responsive."""
    from threading import Thread

    result = {}

    def execute():
        try:
            result["value"] = task()
        except Exception as exc:
            result["error"] = exc

    worker = Thread(target=execute, name="MatchFinderMetadata", daemon=True)
    worker.start()
    while worker.is_alive():
        progress.update(10, "Consultando calendario y cadenas anunciadas…")
        xbmc.sleep(100)
    worker.join()
    if "error" in result:
        raise result["error"]
    return result.get("value")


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
    cache_dir = os.path.dirname(config["channel_db_path"])
    progress = xbmcgui.DialogProgress()
    initial_message = (
        "Cargando el partido seleccionado…"
        if match_id else "Comprobando partidos con emisiones disponibles…"
    )
    progress.create("MatchFinder", initial_message)
    try:
        source_registry = create_event_source_registry(cache_dir=cache_dir)

        def collect_metadata():
            fixtures, selected = load_fixture_schedule(
                source_registry,
                team_filter=team_filter,
                team_only=team_only,
                club=club,
                today_only=today_only,
                match_id=match_id,
                cache_dir=cache_dir,
                logger=log,
                info_level=xbmc.LOGINFO,
                warning_level=xbmc.LOGWARNING,
            )
            detail_filter = team_filter
            broadcasts = None
            if match_id and selected is not None:
                if not team_only:
                    detail_filter = selected.get("home_team") or ""
                from resources.lib.broadcast_schedule_service import load_broadcast_schedule
                broadcasts = load_broadcast_schedule(
                    source_registry,
                    cache_dir=cache_dir,
                    timeout=config.get("timeout", 10),
                    team_filter=detail_filter,
                    logger=log,
                    info_level=xbmc.LOGINFO,
                    warning_level=xbmc.LOGWARNING,
                )
            elif unmatched_only:
                broadcasts = ([], [])
            return fixtures, selected, detail_filter, broadcasts

        matches, selected_match, team_filter, broadcast_data = _run_metadata_task(
            progress, collect_metadata
        )
        if match_id:
            if selected_match is None:
                notify("El partido ya no aparece en la agenda actual. Actualiza la lista.")
                xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
                return
            home = selected_match.get("home_team") or "Local"
            away = selected_match.get("away_team") or "Visitante"
            progress.update(20, "Buscando fuentes adicionales para {} - {}…".format(home, away))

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
            source_registry, matches, config, team_filter,
            broadcast_data=broadcast_data,
        )
    finally:
        progress.close()

    configure_ui(globals())
    render_match_detail(
        matches, selected_match, match_id, team_only, today_only, unmatched_only, data
    )



def show_source_diagnostics():
    """Display technical provider/host health and neutral candidate inventory."""
    import os
    from datetime import datetime
    from resources.lib.event_sources import create_event_source_registry
    from resources.lib.source_inventory import list_candidate_sources

    config = load_config(ADDON)
    cache_dir = os.path.dirname(config["channel_db_path"])
    registry = create_event_source_registry(cache_dir=cache_dir)
    rows = registry.circuit_breaker.snapshot()
    lines = []
    if not rows:
        lines.append(
            "Todavía no hay diagnósticos técnicos guardados. "
            "Abre la agenda para consultar las fuentes."
        )
    else:
        lines.extend([
            "SALUD TÉCNICA | PROVEEDORES Y DOMINIOS",
            "TIPO | IDENTIFICADOR | ESTADO | FALLOS | ÚLTIMO INTENTO | REINTENTO",
            "-" * 96,
        ])
        for row in rows:
            def stamp(value):
                try:
                    return datetime.fromtimestamp(float(value)).strftime("%d/%m %H:%M")
                except (TypeError, ValueError, OSError, OverflowError):
                    return "—"
            remaining = int(row.get("cooldown_remaining") or 0)
            retry = "{} min".format(max(1, (remaining + 59) // 60)) if remaining else "ahora"
            scope = row.get("cooldown_scope") or "provider"
            kind = "DOMINIO" if scope == "host" else "PROVEEDOR"
            lines.append("{} | {} | {} | {} | {} | {}".format(
                kind, row["provider_id"], row["status"],
                row["consecutive_failures"], stamp(row.get("last_attempt")), retry,
            ))
            if row.get("source_url"):
                lines.append("  Referencia: {}".format(row["source_url"]))
            if row.get("error_type"):
                lines.append("  Excepción: {}".format(row["error_type"]))
            if row.get("error"):
                lines.append("  Error: {}".format(row["error"][:180]))

    lines.extend(["", "INVENTARIO DE CANDIDATAS (PENDIENTES DE EVALUACIÓN TÉCNICA)"])
    for candidate in list_candidate_sources(rows):
        lines.append("{} | tipo={} | disponibilidad={} | prioridad={} | calidad={}".format(
            candidate["name"], candidate["entity_type"],
            candidate["availability_status"], candidate["priority"],
            candidate["metadata_quality"],
        ))
    lines.append("")
    lines.append(
        "Este módulo registra disponibilidad y calidad técnica. "
        "No realiza clasificación ni filtrado de autorización."
    )
    from resources.lib.source_diagnostics_dialog import show_source_diagnostics as show_dialog
    show_dialog(ADDON.getAddonInfo("path"), "Diagnóstico e inventario de fuentes", "\n".join(lines))
