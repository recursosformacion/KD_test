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

    stream_headers = {}
    if referer:
        stream_headers["Referer"] = referer
    if user_agent:
        stream_headers["User-Agent"] = user_agent

    # For ordinary HTTP(S) candidates, let Kodi's own inputstream stack decide
    # whether the URL is playable. A Python urllib probe is not equivalent to Kodi:
    # it may lack provider-specific behavior, and rejecting here hides valid feeds.
    # EasyProxy remains explicitly checked because it is a separate resolver service.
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
