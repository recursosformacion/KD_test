# -*- coding: utf-8 -*-
"""Match schedule controller: fixture loading, discovery and rendering."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


DETAIL_CACHE_TTL_SECONDS = 180


def _detail_cache_path(cache_dir, match_id, team_only, today_only):
    import hashlib
    import os
    key = "{}|{}|{}".format(
        match_id, int(bool(team_only)), int(bool(today_only))
    )
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return os.path.join(cache_dir, "match_detail_cache", digest + ".json")


def _read_detail_cache(path):
    import json
    import os
    import time
    try:
        if not path or not os.path.isfile(path):
            return None
        if time.time() - os.path.getmtime(path) > DETAIL_CACHE_TTL_SECONDS:
            return None
        with open(path, "r", encoding="utf-8") as stream:
            payload = json.load(stream)
        if not isinstance(payload, dict):
            return None
        if not payload.get("data") or not payload.get("selected_match"):
            return None
        return payload
    except (OSError, ValueError, TypeError):
        return None


def _write_detail_cache(path, matches, selected_match, data):
    import json
    import os
    import time
    if not path:
        return
    try:
        directory = os.path.dirname(path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        temporary = path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as stream:
            json.dump({
                "saved_at": time.time(),
                "matches": matches,
                "selected_match": selected_match,
                "data": data,
            }, stream, ensure_ascii=False)
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError):
        pass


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
    detail_cache = (
        _detail_cache_path(cache_dir, match_id, team_only, today_only)
        if match_id else None
    )
    if detail_cache:
        cached = _read_detail_cache(detail_cache)
        if cached:
            configure_ui(globals())
            render_match_detail(
                cached.get("matches") or [],
                cached.get("selected_match"),
                match_id,
                team_only,
                today_only,
                unmatched_only,
                cached.get("data") or {},
            )
            return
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
                    fixtures=fixtures,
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
        _write_detail_cache(detail_cache, matches, selected_match, data)
    finally:
        progress.close()

    configure_ui(globals())
    render_match_detail(
        matches, selected_match, match_id, team_only, today_only, unmatched_only, data
    )



def show_daddylive_events():
    """List DaddyLive announcements and published unverified candidate links."""
    import os
    from resources.lib.daddylive_schedule import fetch_daddylive_broadcasts

    config = load_config(ADDON)
    cache_path = os.path.join(
        os.path.dirname(config["channel_db_path"]), "spanish_broadcasts.json"
    )
    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Consultando eventos públicos de DaddyLive…")
    try:
        rows = fetch_daddylive_broadcasts(
            cache_path=cache_path,
            timeout=config.get("timeout", 10),
        )
    except Exception as exc:
        log("No se pudo obtener la lista pública de DaddyLive: {}".format(exc), xbmc.LOGWARNING)
        notify(
            "No se pudo consultar la lista pública de DaddyLive desde esta red.",
            icon=xbmcgui.NOTIFICATION_WARNING,
        )
        rows = []
    finally:
        progress.close()

    rows.sort(key=lambda row: (
        str(row.get("league") or "").casefold(),
        str(row.get("home_team") or "").casefold(),
        str(row.get("away_team") or "").casefold(),
    ))
    for row in rows[:300]:
        channels = row.get("channels") or []
        channel = ", ".join(str(value) for value in channels[:3]) or "Canal no indicado"
        league = row.get("league") or "Fútbol"
        home = row.get("home_team") or "Local"
        away = row.get("away_team") or "Visitante"
        event_url = str(row.get("url") or "").strip()
        headers = row.get("http_headers") or {}
        label = "{} · {} - {} · {}".format(league, home, away, channel)
        if event_url:
            label += " · ENLACE NO VERIFICADO"
            item = xbmcgui.ListItem(label=label, label2=event_url)
            item.setInfo("video", {
                "title": "{} — {} - {}".format(league, home, away),
                "plot": (
                    "Anuncio de DaddyLive recogido de un espejo público.\n"
                    "Competición: {}\nPartido: {} - {}\nCanal indicado: {}\n\n"
                    "No verificado: no se garantiza disponibilidad, calidad ni "
                    "derechos. Se reproduce como candidata independiente.\nURL:\n{}"
                ).format(league, home, away, channel, event_url),
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            item.addContextMenuItems([
                (
                    "Mostrar URL publicada",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=event_url, title=channel,
                    )),
                ),
                (
                    "Comprobar calidad",
                    "RunPlugin({})".format(action_url(
                        "quality_check", url=event_url, title=channel,
                        ref=headers.get("Referer", ""),
                        ua=headers.get("User-Agent", ""),
                    )),
                ),
            ])
            target = action_url(
                "play_candidate",
                url=event_url,
                title="{} - {}".format(home, away),
                source="DaddyLive",
                legal="unknown",
                kind=row.get("url_kind") or "direct_candidate",
                referer=headers.get("Referer", ""),
                ua=headers.get("User-Agent", ""),
            )
        else:
            item = xbmcgui.ListItem(label=label)
            item.setInfo("video", {
                "title": "{} — {} - {}".format(league, home, away),
                "plot": (
                    "Anuncio de DaddyLive recogido de un espejo público.\n"
                    "Competición: {}\nPartido: {} - {}\nCanal indicado: {}\n\n"
                    "El anuncio no publica un enlace de reproducción."
                ).format(league, home, away, channel),
                "mediatype": "video",
            })
            target = action_url("daddylive_events")
        xbmcplugin.addDirectoryItem(HANDLE, target, item, isFolder=False)
    if not rows:
        add_item(
            "No hay eventos públicos de DaddyLive disponibles ahora.",
            action_url("daddylive_events"),
            is_folder=False,
        )
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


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
