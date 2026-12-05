# -*- coding: utf-8 -*-
"""Kodi presentation helpers for football match source lists.

This module owns only list-item construction. Discovery, matching, persistence and
playback remain in addon.py and their existing service modules.
"""


def _add_item(xbmcgui, xbmcplugin, handle, target, label, plot,
              is_folder=False, label2=None, playable=False, context_items=None):
    item = xbmcgui.ListItem(label=label, label2=label2 or "")
    item.setInfo("video", {"title": label, "plot": plot, "mediatype": "video"})
    if playable:
        item.setProperty("IsPlayable", "true")
    if context_items:
        item.addContextMenuItems(context_items)
    xbmcplugin.addDirectoryItem(handle, target, item, isFolder=is_folder)


def _may_show_url(source, show_source_urls):
    """Only show a URL when explicitly enabled and its rights status is authorized."""
    return bool(
        show_source_urls
        and str(source.get("legal_status") or "").strip().casefold() == "authorized"
        and source.get("url")
    )


def add_unmatched_source_items(sources, *, xbmcgui, xbmcplugin, handle, action_url):
    for source in sources[:200]:
        source_label = source.get("source_channel") or "Fuente externa"
        _add_item(
            xbmcgui, xbmcplugin, handle, action_url("schedule"),
            "[COLOR yellow]SIN ASOCIAR · NO VERIFICADA[/COLOR] · {} · {}".format(
                source.get("title") or "Evento anunciado", source_label
            ),
            (
                "Evento publicado por una lista externa, todavía sin asociación "
                "demostrable a un partido de ESPN.\nProveedor: {}\n"
                "Estado: no verificado."
            ).format(source_label),
        )
    return len(sources[:200])


def add_linear_source_items(groups, *, xbmcgui, xbmcplugin, handle, action_url,
                            show_source_urls=False):
    count = 0
    for match, sources in groups[:100]:
        when = match.get("kickoff_local") or "EN DIRECTO"
        for source in sources:
            source_label = source.get("source_channel") or "Canal de televisión"
            show_url = _may_show_url(source, show_source_urls)
            url = source.get("url") or ""
            plot = (
                "{} vs {}\n{}\nCanal: {}\n"
                "Esta dirección corresponde al canal lineal, no a una señal individual "
                "del encuentro. Puede estar emitiendo otra programación aunque el "
                "calendario anuncie este partido."
            ).format(
                match.get("home_team") or "", match.get("away_team") or "",
                when, source_label,
            )
            if show_url:
                plot += "\nDirección autorizada del canal:\n{}".format(url)
            item = xbmcgui.ListItem(
                label="[COLOR yellow]CANAL LINEAL · CANDIDATA SIN VERIFICAR[/COLOR] · {} · {}".format(
                    match.get("name") or "Partido", source_label
                )
            )
            item.setInfo("video", {
                "title": "{} — {}".format(match.get("name") or "Partido", source_label),
                "plot": plot,
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            context_items = []
            if show_url:
                context_items.append((
                    "Mostrar dirección del canal",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=url, title=source_label
                    )),
                ))
            if context_items:
                item.addContextMenuItems(context_items)
            xbmcplugin.addDirectoryItem(
                handle,
                action_url(
                    "play_candidate", url=url,
                    title=match.get("name") or source_label,
                    source=source_label, legal=source.get("legal_status") or "unknown",
                    kind="linear_channel",
                    referer=(source.get("http_headers") or {}).get("Referer", ""),
                    ua=(source.get("http_headers") or {}).get("User-Agent", ""),
                ),
                item, isFolder=False,
            )
            count += 1
    return count


def add_unverified_source_items(groups, *, xbmcgui, xbmcplugin, handle, action_url):
    count = 0
    for match, sources in groups[:100]:
        when = "EN DIRECTO" if match.get("state") == "in" else (
            match.get("kickoff_local") or "Próximo"
        )
        match_label = "{} · {} — {}".format(
            when, match.get("league") or "Fútbol", match.get("name") or "Partido"
        )
        for source in sources:
            source_label = source.get("source_channel") or source.get("title") or "Fuente de terceros"
            item = xbmcgui.ListItem(
                label="[COLOR yellow]ANUNCIO NO VERIFICADO[/COLOR] · {} · {}".format(
                    match_label, source_label
                )
            )
            item.setInfo("video", {
                "title": "{} — {}".format(match.get("name") or "Partido", source_label),
                "plot": (
                    "{} vs {}\n{}\nFuente: {}\n"
                    "El proveedor anuncia este evento. La disponibilidad no está verificada."
                ).format(
                    match.get("home_team") or "", match.get("away_team") or "",
                    match.get("kickoff_local") or "", source_label,
                ),
                "mediatype": "video",
            })
            xbmcplugin.addDirectoryItem(
                handle, action_url("schedule"), item, isFolder=False
            )
            count += 1
    return count


def add_verified_source_items(groups, *, xbmcgui, xbmcplugin, handle, action_url,
                              show_source_urls=False):
    count = 0
    for match, sources in groups[:100]:
        when = "EN DIRECTO" if match.get("state") == "in" else (
            match.get("kickoff_local") or "Próximo"
        )
        match_label = "{} · {} — {}".format(
            when, match.get("league") or "Fútbol", match.get("name") or "Partido"
        )
        for source in sources:
            source_label = source.get("title") or source.get("source_channel") or "Fuente directa"
            url = source.get("url") or ""
            show_url = _may_show_url(source, show_source_urls)
            item = xbmcgui.ListItem(
                label="{} · {}".format(match_label, source_label),
                label2=url if show_url else "",
            )
            plot = "{} vs {}\n{}\nFuente: {}".format(
                match.get("home_team") or "",
                match.get("away_team") or "",
                match.get("kickoff_local") or "",
                source.get("source_channel") or source_label,
            )
            if show_url:
                plot += "\nDirección autorizada de vídeo:\n{}".format(url)
            item.setInfo("video", {
                "title": "{} — {}".format(match.get("name") or "Partido", source_label),
                "plot": plot,
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            context_items = []
            if show_url:
                context_items.append((
                    "Mostrar dirección de vídeo",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=url, title=source_label
                    )),
                ))
            if context_items:
                item.addContextMenuItems(context_items)
            xbmcplugin.addDirectoryItem(
                handle,
                action_url(
                    "play_candidate", url=url,
                    title=match.get("name") or source_label,
                    source=source.get("source_channel", ""),
                ),
                item, isFolder=False,
            )
            count += 1
    return count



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
            if not official and not is_spanish_channel(channel_name):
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
                    state_label, when, home, away, channel_name, suffix
                )
            )
            item.setInfo("video", {
                "title": "{} — {}".format(home + " - " + away, channel_name),
                "plot": (
                    "Canal anunciado para el encuentro.\n"
                    "Partido: {} - {}\nFecha: {}\nCanal: {}\n"
                    "La dirección oficial abre la plataforma del operador; "
                    "no equivale a una URL directa de vídeo."
                ).format(home, away, when, channel_name),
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
