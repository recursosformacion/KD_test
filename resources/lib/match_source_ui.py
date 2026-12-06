# -*- coding: utf-8 -*-
"""Kodi presentation helpers for football match source lists."""
from urllib.parse import urlsplit

SOURCE_LEGEND = (
    "TV = canal lineal anunciado para el partido (no verificado). "
    "NotV = candidata de terceros no verificada. "
    "Web = página externa que se abre en el navegador."
)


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
    count = 0
    for source in sources[:200]:
        source_label = source.get("source_channel") or "Fuente externa"
        source_title = source.get("title") or "Evento anunciado"
        url = str(source.get("url") or "").strip()
        headers = source.get("http_headers") or {}
        plot = (
            "Evento publicado por una lista externa, todavía sin asociación "
            "demostrable a un partido de ESPN.\nProveedor: {}\n"
            "Estado: no verificado.\nURL publicada:\n{}\n\n{}"
        ).format(source_label, url or "No publicada", SOURCE_LEGEND)
        if not url:
            _add_item(
                xbmcgui, xbmcplugin, handle,
                action_url(
                    "scheduled_info", home="", away="", when="",
                    channels=source_label, state="SIN ASOCIAR",
                ),
                "[COLOR yellow]NotV · Sin asociar[/COLOR] · {} · {}".format(
                    source_title, source_label
                ),
                plot,
            )
        elif _is_direct_media_url(url, source.get("url_kind")):
            item = xbmcgui.ListItem(
                label=(
                    "[COLOR yellow]NotV · Reproducir[/COLOR] · {} · {}"
                ).format(source_title, source_label),
                label2=url,
            )
            item.setInfo("video", {
                "title": source_title, "plot": plot, "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            item.addContextMenuItems([
                (
                    "Mostrar URL publicada",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=url, title=source_label,
                    )),
                ),
                _quality_command(url, source_label, headers, action_url),
            ])
            xbmcplugin.addDirectoryItem(
                handle,
                action_url(
                    "play_candidate", url=url, title=source_title,
                    source=source_label, legal="unknown",
                    kind="direct_candidate",
                    referer=headers.get("Referer", ""),
                    ua=headers.get("User-Agent", ""),
                ),
                item, isFolder=False,
            )
        else:
            item = xbmcgui.ListItem(
                label=(
                    "[COLOR yellow]NotV · Web[/COLOR] · {} · {}"
                ).format(source_title, source_label),
                label2=url,
            )
            item.setInfo("video", {
                "title": source_title,
                "plot": plot + "\nSe abrirá en el navegador del sistema.",
                "mediatype": "video",
            })
            item.addContextMenuItems([(
                "Mostrar URL publicada",
                "RunPlugin({})".format(action_url(
                    "show_candidate_url", url=url, title=source_label,
                )),
            )])
            xbmcplugin.addDirectoryItem(
                handle,
                action_url(
                    "open_external_candidate", url=url,
                    title=source_label, legal="unknown",
                ),
                item, isFolder=False,
            )
        count += 1
    return count


def add_linear_source_items(groups, *, xbmcgui, xbmcplugin, handle, action_url,
                            show_source_urls=False):
    count = 0
    for match, sources in groups[:100]:
        when = match.get("kickoff_local") or "EN DIRECTO"
        home = match.get("home_team") or "Local"
        away = match.get("away_team") or "Visitante"
        home_away = "{} - {}".format(home, away)
        for source in sources:
            source_label = source.get("source_channel") or "Canal de televisión"
            if source.get("region_mismatch"):
                source_label += " · otra región"
            url = str(source.get("url") or "").strip()
            headers = source.get("http_headers") or {}
            direct = _is_direct_media_url(url, source.get("url_kind"))
            plot = (
                "{} vs {}\n{}\nCanal: {}\n"
                "Canal anunciado por TVEvents para este partido; puede estar "
                "emitiendo otra programación.\n\n{}"
            ).format(home, away, when, source_label, SOURCE_LEGEND)
            if source.get("region_mismatch"):
                plot += (
                    "\nLa señal pertenece a otra región del mismo canal; puede "
                    "estar geobloqueada o no corresponder a la emisión local."
                )
            if not direct:
                # A web page or proxy endpoint cannot be demuxed as HLS. Open it
                # in the system browser instead of letting Kodi fail with a
                # demuxer error that only shows an unreadable playback dialog.
                item = xbmcgui.ListItem(
                    label=(
                        "[COLOR yellow]TV · Web[/COLOR] · {} · {}"
                    ).format(home_away, source_label),
                    label2=url,
                )
                item.setInfo("video", {
                    "title": "{} — {}".format(home_away, source_label),
                    "plot": plot + "\nURL:\n{}\nSe abrirá en el navegador del sistema.".format(
                        url or "No publicada"
                    ),
                    "mediatype": "video",
                })
                item.addContextMenuItems([(
                    "Mostrar dirección del canal",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=url, title=source_label,
                    )),
                )])
                xbmcplugin.addDirectoryItem(
                    handle,
                    action_url(
                        "open_external_candidate", url=url,
                        title=source_label, legal="unknown",
                    ),
                    item, isFolder=False,
                )
                count += 1
                continue

            show_url = _may_show_url(source, show_source_urls)
            if show_url:
                plot += "\nDirección del canal:\n{}".format(url)
            item = xbmcgui.ListItem(
                label="[COLOR yellow]TV · NotV[/COLOR] · {} · {}".format(
                    home_away, source_label
                )
            )
            item.setInfo("video", {
                "title": "{} — {}".format(home_away, source_label),
                "plot": plot,
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            context_items = [_quality_command(url, source_label, headers, action_url)]
            if show_url:
                context_items.append((
                    "Mostrar dirección del canal",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=url, title=source_label
                    )),
                ))
            item.addContextMenuItems(context_items)
            xbmcplugin.addDirectoryItem(
                handle,
                action_url(
                    "play_candidate", url=url,
                    title=home_away,
                    source=source_label, legal=source.get("legal_status") or "unknown",
                    kind="linear_channel",
                    referer=headers.get("Referer", ""),
                    ua=headers.get("User-Agent", ""),
                ),
                item, isFolder=False,
            )
            count += 1
    return count


def _is_direct_media_url(url, url_kind=""):
    if str(url_kind or "").strip().casefold() == "direct_candidate":
        return True
    try:
        path = urlsplit(str(url or "")).path.casefold()
    except ValueError:
        return False
    return path.endswith((".m3u8", ".mpd", ".mp4", ".mkv", ".ts"))


def _quality_command(url, title, headers, action_url):
    headers = headers or {}
    return (
        "Comprobar calidad",
        "RunPlugin({})".format(action_url(
            "quality_check", url=url, title=title,
            ref=headers.get("Referer", ""),
            ua=headers.get("User-Agent", ""),
        )),
    )


def add_unverified_source_items(groups, *, xbmcgui, xbmcplugin, handle, action_url):
    """Render pending third-party candidates as actionable but unverified links."""
    count = 0
    for match, sources in groups[:100]:
        when = "EN DIRECTO" if match.get("state") == "in" else (
            match.get("kickoff_local") or "Próximo"
        )
        home = match.get("home_team") or "Local"
        away = match.get("away_team") or "Visitante"
        match_label = "{} · {} — {} - {}".format(
            when, match.get("league") or "Fútbol", home, away
        )
        for source in sources:
            source_label = (
                source.get("source_channel")
                or source.get("title")
                or "Fuente de terceros"
            )
            if source.get("match_kind") == "competition":
                source_label += " (genérico)"
            url = str(source.get("url") or "").strip()
            headers = source.get("http_headers") or {}
            title = "{} - {} — {}".format(home, away, source_label)
            plot = (
                "{} vs {}\n{}\nFuente: {}\n\n"
                "El proveedor anuncia este evento. La disponibilidad, la calidad "
                "y los derechos no están verificados.\nURL publicada:\n{}\n\n{}"
            ).format(
                home, away, match.get("kickoff_local") or "",
                source_label, url or "No publicada", SOURCE_LEGEND,
            )
            if source.get("match_kind") == "competition":
                plot += (
                    "\nFUENTE GENÉRICA DE COMPETICIÓN: puede estar emitiendo "
                    "otro partido de la misma liga."
                )
            if not url:
                item = xbmcgui.ListItem(
                    label="[COLOR yellow]NotV[/COLOR] · {} · {}".format(
                        match_label, source_label
                    )
                )
                item.setInfo("video", {
                    "title": title, "plot": plot, "mediatype": "video",
                })
                target = action_url(
                    "scheduled_info",
                    home=match.get("home_team") or "",
                    away=match.get("away_team") or "",
                    when=when,
                    channels=source_label,
                    state="NotV",
                )
            elif _is_direct_media_url(url, source.get("url_kind")):
                item = xbmcgui.ListItem(
                    label=(
                        "[COLOR yellow]NotV · Reproducir[/COLOR] · {} · {}"
                    ).format(match_label, source_label),
                    label2=url,
                )
                item.setInfo("video", {
                    "title": title, "plot": plot, "mediatype": "video",
                })
                item.setProperty("IsPlayable", "true")
                item.addContextMenuItems([
                    (
                        "Mostrar URL publicada",
                        "RunPlugin({})".format(action_url(
                            "show_candidate_url", url=url, title=source_label,
                        )),
                    ),
                    _quality_command(url, source_label, headers, action_url),
                ])
                target = action_url(
                    "play_candidate",
                    url=url,
                    title="{} - {}".format(home, away),
                    source=source_label,
                    legal="unknown",
                    kind="direct_candidate",
                    referer=headers.get("Referer", ""),
                    ua=headers.get("User-Agent", ""),
                )
            else:
                item = xbmcgui.ListItem(
                    label=(
                        "[COLOR yellow]NotV · Web[/COLOR] · {} · {}"
                    ).format(match_label, source_label),
                    label2=url,
                )
                item.setInfo("video", {
                    "title": title,
                    "plot": plot + "\nSe abrirá en el navegador del sistema.",
                    "mediatype": "video",
                })
                item.addContextMenuItems([(
                    "Mostrar URL publicada",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=url, title=source_label,
                    )),
                )])
                target = action_url(
                    "open_external_candidate",
                    url=url,
                    title=source_label,
                    legal="unknown",
                )
            xbmcplugin.addDirectoryItem(handle, target, item, isFolder=False)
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
            context_items = [
                _quality_command(
                    url, source_label, source.get("http_headers"), action_url
                )
            ]
            if show_url:
                context_items.append((
                    "Mostrar dirección de vídeo",
                    "RunPlugin({})".format(action_url(
                        "show_candidate_url", url=url, title=source_label
                    )),
                ))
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
