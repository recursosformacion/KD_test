# -*- coding: utf-8 -*-
"""Kodi presentation helpers for football match source lists."""

def add_fixture_items(matches, *, xbmcgui, xbmcplugin, handle, action_url,
                      team_only=False, today_only=False, add_item=None):
    """Render the fixture agenda without performing source discovery."""
    count = 0
    for match in (matches or [])[:200]:
        home = match.get("home_team") or "Local"
        away = match.get("away_team") or "Visitante"
        when = (
            match.get("kickoff_time" if today_only else "kickoff_local")
            or match.get("kickoff_local")
            or "Hora por confirmar"
        )
        if match.get("state") == "in":
            detail = str(match.get("status_detail") or "").strip()
            state = "EN DIRECTO{}".format(" · " + detail if detail else "")
        else:
            state = when
        label = "{} · {} · {} - {}".format(
            state,
            match.get("league") or "Fútbol",
            home,
            away,
        )
        target = action_url(
            "match_detail",
            match_id=match.get("id") or "",
            team="1" if team_only else "",
            today="1" if today_only else "",
        )
        if add_item is not None:
            add_item(label, target, is_folder=True)
        else:
            item = xbmcgui.ListItem(label=label)
            xbmcplugin.addDirectoryItem(handle, target, item, isFolder=True)
        count += 1

    if not count:
        message = (
            "No hay partidos de hoy en las competiciones consultadas."
            if today_only
            else "No hay partidos en la agenda consultada."
        )
        target = action_url(
            "schedule",
            team="1" if team_only else "",
            today="1" if today_only else "",
        )
        if add_item is not None:
            add_item(message, target, is_folder=False)
        else:
            item = xbmcgui.ListItem(label=message)
            xbmcplugin.addDirectoryItem(handle, target, item, isFolder=False)
    return count


def add_scheduled_broadcast_items(
    rows, *, xbmcgui, xbmcplugin, handle, action_url,
    official_broadcaster_page, is_spanish_channel, team_only=False, today_only=False,
):
    """Render future TV schedule announcements and official broadcaster destinations.

    This is schedule metadata only. It never resolves a media URL or labels a
    linear broadcaster page as an event-specific stream.
    """
    count = 0
    for row in (rows or [])[:100]:
        state_label = {
            "scheduled": "PROGRAMADO",
            "precheck": "A 15 MIN · PENDIENTE DE URL",
            "awaiting_stream": "EN HORA · PENDIENTE DE URL",
        }.get(row.get("schedule_state"), "PROGRAMADO")
        home = row.get("home_team") or "Local"
        away = row.get("away_team") or "Visitante"
        when = row.get("kickoff_local") or "Hora por confirmar"
        provider_id = str(row.get("provider_id") or "")
        independent_note = (
            " · anuncio de DaddyLive (independiente; derechos no verificados)"
            if provider_id == "daddylive_schedule" else ""
        )
        event_url = (
            str(row.get("url") or "").strip()
            if provider_id == "daddylive_schedule" else ""
        )
        if event_url:
            channel_name = (row.get("channels") or ["DaddyLive"])[0]
            headers = row.get("http_headers") or {}
            item = xbmcgui.ListItem(
                label="{} · {} · {} - {} · {} · NotV".format(
                    state_label, when, home, away, channel_name
                ),
                label2=event_url,
            )
            item.setInfo("video", {
                "title": "{} — {}".format(home + " - " + away, channel_name),
                "plot": (
                    "Enlace publicado por DaddyLive en un espejo público.\n"
                    "Partido: {} - {}\nFecha: {}\nCanal indicado: {}\n\n"
                    "No verificado: no se garantiza disponibilidad, calidad ni "
                    "derechos. Se reproduce como candidata independiente.\nURL:\n{}"
                ).format(home, away, when, channel_name, event_url),
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            item.addContextMenuItems([
                (
                    "Mostrar URL publicada",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=event_url, title=channel_name,
                    )),
                ),
                (
                    "Comprobar calidad",
                    "RunPlugin({})".format(action_url(
                        "quality_check", url=event_url, title=channel_name,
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
            xbmcplugin.addDirectoryItem(handle, target, item, isFolder=False)
            count += 1
            continue
        channel_entries = []
        seen_channels = set()
        for announced_channel in row.get("channels") or []:
            channel_name = str(announced_channel).strip()
            key = channel_name.casefold()
            if not channel_name or key in seen_channels:
                continue
            seen_channels.add(key)
            official = official_broadcaster_page(channel_name)
            # Keep linkable official platforms and Spain-tagged channels.
            if (not official and not is_spanish_channel(channel_name)
                    and provider_id != "daddylive_schedule"):
                continue
            channel_entries.append((channel_name, official))

        channel_entries.sort(key=lambda entry: (
            0 if entry[1] and entry[1].get("url") else 1,
            entry[0].casefold(),
        ))
        channel_entries = channel_entries[:30]

        if not channel_entries:
            add_label = "{} · {} · {} - {} · Sin emisor en España anunciado".format(
                state_label, when, home, away
            )
            target = action_url(
                "scheduled_info", home=home, away=away, when=when,
                channels="Sin emisor en España", state=state_label,
                team="1" if team_only else "",
                today="1" if today_only else "",
            )
            item = xbmcgui.ListItem(label=add_label)
            xbmcplugin.addDirectoryItem(handle, target, item, isFolder=False)
            count += 1
            continue

        seen_official = set()
        for channel_name, official in channel_entries:
            if official and official.get("url"):
                key = official["url"].casefold()
                if key in seen_official:
                    continue
                seen_official.add(key)
                target = action_url(
                    "open_external_candidate",
                    url=official["url"],
                    title=official.get("label") or channel_name,
                    legal="authorized",
                )
                suffix = " · abrir web oficial"
            else:
                target = action_url(
                    "scheduled_info", home=home, away=away, when=when,
                    channels=channel_name, state=state_label,
                    team="1" if team_only else "",
                    today="1" if today_only else "",
                )
                suffix = " · sin enlace oficial configurado"
            item = xbmcgui.ListItem(
                label="{} · {} · {} - {} · {}{}".format(
                    state_label, when, home, away, channel_name, suffix + independent_note
                )
            )
            item.setInfo("video", {
                "title": "{} — {}".format(home + " - " + away, channel_name),
                "plot": (
                    "Canal anunciado para el encuentro.\n"
                    "Partido: {} - {}\nFecha: {}\nCanal: {}\n"
                    "La dirección oficial abre la plataforma del operador; "
                    "no equivale a una URL directa de vídeo.{}"
                ).format(home, away, when, channel_name, independent_note),
                "mediatype": "video",
            })
            xbmcplugin.addDirectoryItem(handle, target, item, isFolder=False)
            count += 1
    return count



def confirm_scheduled_refresh(dialog, home, away, when, state):
    """Ask whether to refresh a fixture whose guide entry has no video URL."""
    message = (
        "{} - {}\n{}\n\n"
        "La guía anuncia el encuentro, pero todavía no hay una URL de vídeo asociada. "
        "Los nombres de canales anunciados no son enlaces de reproducción.\n\n"
        "¿Quieres volver a consultar ahora la agenda y las fuentes?"
    ).format(home or "Local", away or "Visitante", when or "Hora por confirmar")
    return dialog.yesno("MatchFinder · {}".format(state or "Programado"), message)
