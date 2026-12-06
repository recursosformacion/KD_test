# -*- coding: utf-8 -*-
"""Kodi playback and external candidate opening actions."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


def play_channel(identifier):
    repo = repository()
    ch = repo.get_channel(identifier)
    if not ch or not ch.get("stream_url"):
        notify("Este canal no tiene un stream directo reproducible todavía.", icon=xbmcgui.NOTIFICATION_WARNING)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    item = xbmcgui.ListItem(path=ch["stream_url"])
    item.setLabel(ch.get("display_name") or ch["identifier"])
    if ch.get("tvg_logo"):
        item.setArt({"thumb": ch["tvg_logo"], "icon": ch["tvg_logo"]})
    xbmcplugin.setResolvedUrl(HANDLE, True, item)



def play_stream_candidate(url, title="Partido", source_channel="", use_easyproxy=False, legal_status="unknown", url_kind="authorized", referer="", user_agent=""):
    """Validate media candidates; do not pretend player pages are direct media URLs."""
    from resources.lib.easyproxy import EasyProxyError, resolve_video_url, check_resolved_stream
    from resources.lib.quality_checker import check_stream
    if url_kind == "player_page":
        notify("Es una página de reproductor externa, no una dirección multimedia directa. No se puede reproducir como HLS desde MatchFinder.", icon=xbmcgui.NOTIFICATION_WARNING)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
 
    if not url or not url.lower().startswith(("http://", "https://")):
        notify("La fuente no tiene una dirección de vídeo válida.", icon=xbmcgui.NOTIFICATION_WARNING)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return

    config = load_config(ADDON)

    def record_health(ok):
        try:
            import os
            from resources.lib.source_health import record_source_result
            db_path = config.get("channel_db_path")
            if db_path:
                record_source_result(
                    os.path.join(os.path.dirname(db_path), "source_health.json"),
                    url, ok,
                )
        except Exception:
            pass

    stream_headers = {}
    if referer:
        stream_headers["Referer"] = referer
    if user_agent:
        stream_headers["User-Agent"] = user_agent

    # Fast pre-flight check: a dead host can otherwise keep Kodi blocked for
    # ~50 seconds in CCurlFile::Stat. This caps the wait at 6 seconds and gives
    # a readable notification instead of a frozen screen.
    if not use_easyproxy:
        try:
            probe = check_stream(
                url,
                timeout=min(float(config.get("timeout", 10) or 10), 6.0),
                headers=stream_headers,
            )
        except Exception as exc:
            log("No se pudo comprobar la fuente antes de reproducir: {}".format(exc), xbmc.LOGWARNING)
            probe = {"ok": True}
        if not probe.get("ok"):
            record_health(False)
            reason = probe.get("error") or probe.get("availability") or "sin respuesta"
            notify(
                "La fuente no responde o no es un flujo válido: {}.".format(reason),
                icon=xbmcgui.NOTIFICATION_WARNING,
            )
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
        record_health(True)

    playback_input = url
    if use_easyproxy:
        proxy_base = config.get("easyproxy_url", "").strip()
        if not proxy_base:
            notify("Configura la dirección de EasyProxy en Ajustes de MatchFinder.", icon=xbmcgui.NOTIFICATION_WARNING)
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
        try:
            playback_input = resolve_video_url(
                proxy_base,
                url,
                timeout=config.get("timeout", 10),
                api_password=config.get("easyproxy_api_password", ""),
            )
        except EasyProxyError as exc:
            log("EasyProxy no pudo resolver la fuente candidata: {}".format(exc), xbmc.LOGWARNING)
            notify("EasyProxy no ha podido resolver esta fuente.", icon=xbmcgui.NOTIFICATION_WARNING)
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return

    # The bounded probe above only rejects clearly unreachable/non-media sources.
    # The original provider URL is still handed to Kodi unchanged so its own
    # inputstream stack negotiates redirects, variants and transport.
    if use_easyproxy:
        try:
            result = check_resolved_stream(
                config.get("easyproxy_url", ""),
                playback_input,
                timeout=config.get("timeout", 10),
            )
        except EasyProxyError as exc:
            result = {
                "ok": False,
                "availability": "unavailable",
                "url": playback_input,
                "error": str(exc),
            }
        if not result.get("ok") or result.get("availability") not in ("hls", "direct_stream"):
            notify("EasyProxy no ha podido resolver esta fuente. No se ha eliminado del catálogo.", icon=xbmcgui.NOTIFICATION_WARNING)
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
        playable_url = result.get("url") or playback_input
    else:
        # Preserve the provider URL exactly; Kodi will negotiate redirects,
        # HLS variants and media transport during actual playback.
        playable_url = playback_input

    # Kodi accepts HTTP request headers appended to a media URL after a pipe.
    # Keep the original media URL intact and pass only the M3U-declared headers.
    if stream_headers:
        playable_url = playable_url + "|" + urlencode(stream_headers)
    item = xbmcgui.ListItem(path=playable_url)
    item.setLabel(title)
    item.setInfo("video", {"title": title, "mediatype": "video"})
    item.setProperty("IsPlayable", "true")
    xbmcplugin.setResolvedUrl(HANDLE, True, item)


def _open_url_in_browser(url):
    """Open an HTTP/HTTPS URL using Android intent on LineageOS/Android or webbrowser on desktop."""
    if xbmc.getCondVisibility("System.Platform.Android"):
        safe_url = url.replace('"', "%22")
        xbmc.executebuiltin(
            'StartAndroidActivity("", "android.intent.action.VIEW", "", "{}")'.format(safe_url)
        )
        return True
    return bool(webbrowser.open(url, new=2))


def open_external_candidate(url, title="Fuente externa", legal_status="authorized"):
    """Open a provider-published embed unchanged, unless explicitly classified red."""

    if not url or not url.lower().startswith(("http://", "https://")):
        notify("La fuente externa no tiene una URL HTTP/HTTPS válida.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    try:
        opened = _open_url_in_browser(url)
    except Exception as exc:
        log("No se pudo abrir la fuente externa: {}".format(exc), xbmc.LOGWARNING)
        opened = False
    if opened:
        notify("Fuente externa abierta en el navegador. MatchFinder no modifica el embed.")
    else:
        xbmcgui.Dialog().ok(title, "No se ha podido abrir el navegador del sistema.\n\n{}".format(url))

def show_candidate_url(url, title="Fuente de vídeo"):
    """Display the exact published candidate URL for inspection."""
    if not url:
        notify("Esta fuente no tiene una dirección de vídeo.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    xbmcgui.Dialog().textviewer(title, url)


def show_stream_quality(url, title="Fuente de vídeo", referer="", user_agent=""):
    """Probe one candidate and show its availability, resolution and bitrate."""
    from resources.lib.quality_checker import check_stream

    if not url or not url.lower().startswith(("http://", "https://")):
        notify("La fuente no tiene una dirección de vídeo válida.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    headers = {}
    if referer:
        headers["Referer"] = referer
    if user_agent:
        headers["User-Agent"] = user_agent
    result = check_stream(url, timeout=6, headers=headers)
    lines = []
    if result.get("ok"):
        lines.append("Estado: {}".format(result.get("availability") or "disponible"))
        lines.append("Calidad declarada: {}".format(result.get("quality") or "no indicada"))
        if result.get("height"):
            lines.append("Resolución: {}p".format(result["height"]))
        if result.get("bitrate_kbps"):
            lines.append("Bitrate: {} kbps".format(result["bitrate_kbps"]))
        lines.append("Latencia de comprobación: {} ms".format(result.get("latency_ms") or 0))
    else:
        lines.append("No disponible ahora mismo.")
        lines.append("Estado: {}".format(result.get("availability") or "unavailable"))
        lines.append("Motivo: {}".format(result.get("error") or "sin detalle"))
    lines.append("")
    lines.append("La calidad solo se puede leer si el HLS publica variantes con")
    lines.append("RESOLUTION/BANDWIDTH. Un flujo lento puede deberse al origen.")
    lines.append("")
    lines.append("URL:\n{}".format(url))
    xbmcgui.Dialog().textviewer("Calidad · {}".format(title), "\n".join(lines))
