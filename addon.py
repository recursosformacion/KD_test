# -*- coding: utf-8 -*-
"""Kodi entry point for MatchFinder — worldwide TV, Radio, Football & Other catalogue."""
import os
import sys
import webbrowser
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib.classifier import CATEGORIES, CATEGORY_LABELS, TOPICS
from resources.lib.config import load_config
from resources.lib.storage.channel_repository import ChannelRepository
from resources.lib.utils import log

# Refreshed on every run() call so <reuselanguageinvoker>true</reuselanguageinvoker>
# never reuses a stale plugin handle or outdated add-on settings.
ADDON = None
HANDLE = -1
PAGE_SIZE = 30

STATUS_LABELS = {
    "active": "Activo",
    "pending": "Pendiente",
    "suspect": "Sospechoso",
    "archived": "Archivado",
}

AVAILABILITY_BADGES = {
    "hls": "Verificado",
    "direct_stream": "Verificado",
    "web_platform": "Web oficial",
    "unavailable": "No disponible",
    "invalid_html": "No válido",
    "unknown": "Pendiente",
}


def notify(message, heading="MatchFinder", icon=xbmcgui.NOTIFICATION_INFO):
    xbmcgui.Dialog().notification(heading, message, icon, 5000)


def action_url(action, **params):
    query = {"action": action}
    for k, v in params.items():
        if v is not None and v != "":
            query[k] = str(v)
    return sys.argv[0] + "?" + urlencode(query)


def add_item(label, url, is_folder=False, thumb="", is_playable=False, context_items=None):
    item = xbmcgui.ListItem(label=label)
    if thumb:
        item.setArt({"thumb": thumb, "icon": thumb})
    if is_playable:
        item.setProperty("IsPlayable", "true")
    if context_items:
        item.addContextMenuItems(context_items)
    xbmcplugin.addDirectoryItem(HANDLE, url, item, isFolder=is_folder)


def repository():
    config = load_config(ADDON)
    return ChannelRepository(config["channel_db_path"])


def _channel_label(channel):
    name = channel.get("display_name") or channel.get("identifier") or "Canal"
    star = "★ " if channel.get("is_favorite") else ""
    badge = AVAILABILITY_BADGES.get(channel.get("availability") or "unknown", "Pendiente")
    if channel.get("status") == "pending":
        badge = "Pendiente"
    parts = [badge]
    if channel.get("region") and channel["region"] != "Nacional":
        parts.append(channel["region"])
    elif channel.get("country"):
        parts.append(channel["country"])
    return "{}{} [{}]".format(star, name, " · ".join(parts))


# --- Main navigation: three independent areas ---

def main_menu():
    add_item("TV", action_url("tv_menu"), is_folder=True)
    add_item("RADIO", action_url("radio_menu"), is_folder=True)
    add_item("FÚTBOL", action_url("football_menu"), is_folder=True)
    add_item("Actualizar listas TV y Radio", action_url("export_catalogs", refresh="1"), is_folder=False)
    add_item("Configuración", action_url("settings"), is_folder=False)
    xbmcplugin.endOfDirectory(HANDLE)


def tv_menu():
    add_item("TDT nacionales y autonómicos", action_url("browse", category="TDT"), is_folder=True)
    add_item("Otras cadenas", action_url("browse", category="OTRAS"), is_folder=True)
    add_item("Generar / actualizar tv.m3u", action_url("export_catalogs", refresh="1"), is_folder=False)
    xbmcplugin.endOfDirectory(HANDLE)


def radio_menu():
    add_item("Emisoras por país y región", action_url("browse", category="RADIOS"), is_folder=True)
    add_item("Generar / actualizar radio.m3u", action_url("export_catalogs", refresh="1"), is_folder=False)
    xbmcplugin.endOfDirectory(HANDLE)


def football_menu():
    config = load_config(ADDON)
    club = config.get("football_club") or "FC Barcelona"
    add_item("Partidos de hoy · todas las competiciones", action_url("schedule", today="1"), is_folder=True)
    add_item("Partidos de hoy de {}".format(club), action_url("schedule", team="1", today="1"), is_folder=True)
    add_item("Próximos partidos de {}".format(club), action_url("schedule", team="1"), is_folder=True)
    add_item("Toda la agenda del mes", action_url("schedule"), is_folder=True)
    xbmcplugin.endOfDirectory(HANDLE)


def export_catalog_m3us(refresh=False):
    """Refresh Spanish free-to-air catalogues if requested and write TV/Radio separately."""
    from resources.lib.m3u_writer import write_m3u
    from resources.lib.national_tv import fetch_spanish_national_channels, fetch_spanish_radio_channels
    config = load_config(ADDON)
    repo = ChannelRepository(config["channel_db_path"])
    if refresh:
        progress = xbmcgui.DialogProgress()
        progress.create("MatchFinder", "Actualizando catálogos de TV y Radio…")
        try:
            if config.get("include_national_tv", True):
                channels = fetch_spanish_national_channels(
                    timeout=config.get("timeout", 10),
                    include_regional=config.get("include_regional_tv", True),
                )
                for channel in channels:
                    repo.upsert_catalog_channel(channel)
            if config.get("include_national_radios", True):
                stations = fetch_spanish_radio_channels(
                    timeout=config.get("timeout", 10),
                    include_regional=False,
                )
                for station in stations:
                    repo.upsert_catalog_channel(station)
        finally:
            progress.close()

    tv_entries, radio_entries = [], []
    for channel in repo.list_channels():
        if channel.get("status") != "active" or not channel.get("stream_url"):
            continue
        category = channel.get("category") or "OTRAS"
        entry = {
            "url": channel["stream_url"],
            "title": channel.get("display_name") or channel["identifier"],
            "tvg_id": channel.get("tvg_id", ""),
            "tvg_logo": channel.get("tvg_logo", ""),
            "group": ("TDT - {}".format(channel.get("region")) if category == "TDT" and channel.get("region") else category),
            "is_radio": category == "RADIOS" or bool(channel.get("is_radio")),
        }
        if category == "RADIOS" or entry["is_radio"]:
            radio_entries.append(entry)
        elif category != "FUTBOL":
            tv_entries.append(entry)

    write_m3u(config["tv_m3u_path"], tv_entries)
    write_m3u(config["radio_m3u_path"], radio_entries)
    notify("Listas actualizadas: {} canales de TV y {} emisoras.".format(len(tv_entries), len(radio_entries)))


def admin_menu():
    add_item("Gestionar canales del catálogo", action_url("channels"), is_folder=False)
    add_item("Gestionar palabras clave de búsqueda", action_url("keywords"), is_folder=False)
    add_item("Descubrir canales en Telegram", action_url("discover"), is_folder=False)
    add_item("Invitaciones privadas detectadas", action_url("invites"), is_folder=False)
    add_item("Mostrar ubicación de la lista M3U", action_url("show"), is_folder=False)
    add_item("Configuración del addon", action_url("settings"), is_folder=False)
    xbmcplugin.endOfDirectory(HANDLE)


# --- Hierarchical browsing (Category -> Country -> Region / Topic -> Paginated channels) ---

def browse_category(category, country="", region="", topic="", page=0):
    repo = repository()
    page = max(0, int(page or 0))

    # For TDT and RADIOS: Country -> Region -> Channels
    if category in ("TDT", "RADIOS") and not country:
        countries = repo.list_facets("country", category=category)
        for facet in countries:
            add_item(
                "{} ({})".format(facet["value"], facet["count"]),
                action_url("browse", category=category, country=facet["value"]),
                is_folder=True,
            )
        add_item(
            "+ Explorar cualquier país del mundo",
            action_url("explore_world", category=category),
            is_folder=False,
        )
        xbmcplugin.endOfDirectory(HANDLE)
        return

    if category in ("TDT", "RADIOS") and country and not region:
        regions = repo.list_facets("region", category=category, country=country)
        if len(regions) > 1:
            add_item(
                "Todos en {}".format(country),
                action_url("browse", category=category, country=country, region="__ALL__"),
                is_folder=True,
            )
            for facet in regions:
                add_item(
                    "{} ({})".format(facet["value"], facet["count"]),
                    action_url("browse", category=category, country=country, region=facet["value"]),
                    is_folder=True,
                )
            xbmcplugin.endOfDirectory(HANDLE)
            return

    # For OTRAS: filter by Topic or Country first
    if category == "OTRAS" and not topic and not country:
        topics = repo.list_facets("topic", category="OTRAS")
        if topics:
            for facet in topics:
                add_item(
                    "Temática: {} ({})".format(facet["value"], facet["count"]),
                    action_url("browse", category="OTRAS", topic=facet["value"]),
                    is_folder=True,
                )
        add_item(
            "+ Explorar otras cadenas de cualquier país",
            action_url("explore_world", category="OTRAS"),
            is_folder=False,
        )
        if not topics:
            # Show uncategorized OTRAS channels directly if none have topics yet
            _render_channel_page(repo, category="OTRAS", page=page)
            return
        xbmcplugin.endOfDirectory(HANDLE)
        return

    effective_region = "" if region == "__ALL__" else region
    _render_channel_page(
        repo,
        category=category,
        country=country,
        region=effective_region,
        topic=topic,
        page=page,
    )


def _render_channel_page(repo, category="", country="", region="", topic="", favorites_only=False, page=0):
    offset = page * PAGE_SIZE
    rows = repo.query_channels(
        category=category or None,
        country=country or None,
        region=region or None,
        topic=topic or None,
        favorites_only=favorites_only,
        playable_only=not favorites_only,
        limit=PAGE_SIZE + 1,
        offset=offset,
    )
    has_next = len(rows) > PAGE_SIZE
    page_rows = rows[:PAGE_SIZE]

    if not page_rows and page == 0 and category == "FUTBOL":
        add_item("No hay partidos verificados ahora — Actualizar ahora", action_url("scan"), is_folder=False)
        xbmcplugin.endOfDirectory(HANDLE)
        return

    if page > 0:
        add_item(
            "← Página anterior",
            action_url(
                "favorites" if favorites_only else "browse",
                category=category,
                country=country,
                region=region,
                topic=topic,
                page=page - 1,
            ),
            is_folder=True,
        )

    for ch in page_rows:
        ctx = [
            (
                "Quitar de favoritos" if ch.get("is_favorite") else "Añadir a favoritos",
                "RunPlugin({})".format(action_url("toggle_fav", identifier=ch["identifier"])),
            ),
            (
                "Cambiar categoría",
                "RunPlugin({})".format(action_url("change_cat", identifier=ch["identifier"])),
            ),
        ]
        if ch.get("stream_url"):
            add_item(
                _channel_label(ch),
                action_url("play", identifier=ch["identifier"]),
                is_folder=False,
                thumb=ch.get("tvg_logo", ""),
                is_playable=True,
                context_items=ctx,
            )
        else:
            add_item(
                _channel_label(ch),
                action_url("channel_menu", identifier=ch["identifier"]),
                is_folder=False,
                thumb=ch.get("tvg_logo", ""),
                context_items=ctx,
            )

    if has_next:
        add_item(
            "Página siguiente →",
            action_url(
                "favorites" if favorites_only else "browse",
                category=category,
                country=country,
                region=region,
                topic=topic,
                page=page + 1,
            ),
            is_folder=True,
        )
    xbmcplugin.endOfDirectory(HANDLE)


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



def play_stream_candidate(url, title="Partido", source_channel="", use_easyproxy=False, legal_status="unknown", url_kind="unknown", referer="", user_agent=""):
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


def open_external_candidate(url, title="Fuente externa", legal_status="unknown"):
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


def toggle_favorite(identifier):
    repo = repository()
    ch = repo.get_channel(identifier)
    if not ch:
        return
    updated = repo.set_favorite(identifier, not ch.get("is_favorite"))
    notify("Añadido a favoritos." if updated["is_favorite"] else "Quitado de favoritos.")
    xbmc.executebuiltin("Container.Refresh")


def change_category_dialog(identifier):
    repo = repository()
    ch = repo.get_channel(identifier)
    if not ch:
        return
    cat_labels = [CATEGORY_LABELS[c] for c in CATEGORIES]
    chosen = xbmcgui.Dialog().select(
        "Categoría para {}".format(ch.get("display_name") or identifier),
        cat_labels,
    )
    if chosen < 0:
        return
    new_cat = CATEGORIES[chosen]
    new_topic = None
    if new_cat == "OTRAS":
        t_idx = xbmcgui.Dialog().select("Temática", list(TOPICS))
        if t_idx >= 0:
            new_topic = TOPICS[t_idx]
    repo.set_category(identifier, new_cat, topic=new_topic, lock=True)
    notify("Categoría actualizada a {}.".format(CATEGORY_LABELS[new_cat]))
    xbmc.executebuiltin("Container.Refresh")


# --- Worldwide exploration & search (any country, language, category, topic) ---

def _select_country(registry, timeout=10, allow_worldwide=True):
    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Cargando lista de países…")
    try:
        countries = registry.list_countries(timeout=timeout)
    finally:
        progress.close()

    labels = []
    if allow_worldwide:
        labels.append("Todos los países (mundial)")
    labels.extend("{} ({})".format(c["name"], c["code"]) for c in countries)
    idx = xbmcgui.Dialog().select("Selecciona país", labels)
    if idx < 0:
        return None
    if allow_worldwide and idx == 0:
        return {"code": "", "name": ""}
    return countries[idx - (1 if allow_worldwide else 0)]


def explore_worldwide(preset_category="", ask_query=False):
    from resources.lib.catalog_sources import CatalogRegistry
    config = load_config(ADDON)
    registry = CatalogRegistry()

    country = _select_country(registry, timeout=config["timeout"], allow_worldwide=ask_query)
    if country is None:
        return

    category = preset_category
    if not category:
        cat_options = ["Todas las categorías"] + [CATEGORY_LABELS[c] for c in CATEGORIES]
        c_idx = xbmcgui.Dialog().select("Categoría", cat_options)
        if c_idx < 0:
            return
        category = "" if c_idx == 0 else CATEGORIES[c_idx - 1]

    query = ""
    if ask_query:
        query = (xbmcgui.Dialog().input(
            "Nombre, temática, competición o equipo (opcional)",
            type=xbmcgui.INPUT_ALPHANUM,
        ) or "").strip()

    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Buscando en catálogo mundial…")
    try:
        results = registry.search_worldwide(
            query=query or None,
            country_code=country["code"] or None,
            country_name=country["name"] or None,
            category=category or None,
            limit=50,
            offset=0,
            timeout=config["timeout"],
        )
    finally:
        progress.close()

    if not results:
        notify("No se encontraron canales con esos criterios.")
        return

    labels = [
        "{} [{} · {}]".format(
            item["display_name"],
            CATEGORY_LABELS.get(item["category"], item["category"]),
            item.get("country") or item.get("topic") or item.get("source"),
        )
        for item in results
    ]
    selected = xbmcgui.Dialog().multiselect(
        "Selecciona canales para guardar en tu catálogo ({} encontrados)".format(len(results)),
        labels,
    )
    if not selected:
        return

    repo = repository()
    for idx in selected:
        repo.upsert_catalog_channel(results[idx])
    notify("{} canal(es) guardados en el catálogo.".format(len(selected)))


# --- Keyword sets, Telegram discovery, Invites & Channel administration ---

def _prompt_channel(title):
    value = xbmcgui.Dialog().input(title, type=xbmcgui.INPUT_ALPHANUM)
    return (value or "").strip()


def _create_custom_keyword_set(repo):
    name = (xbmcgui.Dialog().input(
        "Nombre del conjunto personalizado",
        type=xbmcgui.INPUT_ALPHANUM,
    ) or "").strip()
    if not name:
        return None

    words = []
    while True:
        prompt = "Palabra clave #{} para '{}' (vacío para terminar)".format(len(words) + 1, name)
        word = (xbmcgui.Dialog().input(prompt, type=xbmcgui.INPUT_ALPHANUM) or "").strip()
        if not word:
            break
        words.append(word)

    if not words:
        notify("No se introdujo ninguna palabra clave.", icon=xbmcgui.NOTIFICATION_WARNING)
        return None

    try:
        saved = repo.save_keyword_set(name, words, enabled=True)
        notify("Conjunto '{}' guardado ({} palabras).".format(saved["name"], len(saved["keywords"])))
        return saved
    except Exception as exc:
        notify("No se pudo guardar: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)
        return None


def manage_keyword_sets():
    try:
        repo = repository()
        sets = repo.list_keyword_sets()
        enabled_count = sum(1 for s in sets if s["enabled"])
        action = xbmcgui.Dialog().select(
            "Palabras clave — {}/{} conjuntos activos".format(enabled_count, len(sets)),
            [
                "Activar / desactivar conjuntos para búsqueda automática",
                "Crear conjunto personalizado (palabra a palabra)",
                "Ver o editar conjuntos guardados",
            ],
        )
        if action == 0:
            labels = [
                "{} ({} palabras){}".format(
                    s["name"],
                    len(s["keywords"]),
                    "" if s["is_builtin"] else " [Personalizado]",
                )
                for s in sets
            ]
            preselect = [idx for idx, s in enumerate(sets) if s["enabled"]]
            chosen = xbmcgui.Dialog().multiselect(
                "Selecciona los conjuntos activos",
                labels,
                preselect=preselect,
            )
            if chosen is None:
                return
            chosen_set = set(chosen)
            for idx, kset in enumerate(sets):
                should_enable = idx in chosen_set
                if kset["enabled"] != should_enable:
                    repo.set_keyword_set_enabled(kset["name"], should_enable)
            notify("{} conjunto(s) activos guardados.".format(len(chosen_set)))
        elif action == 1:
            _create_custom_keyword_set(repo)
        elif action == 2:
            if not sets:
                notify("No hay conjuntos de palabras clave guardados.")
                return
            labels = [
                "{} ({} palabras) — {}".format(
                    s["name"],
                    len(s["keywords"]),
                    ", ".join(s["keywords"][:3]),
                )
                for s in sets
            ]
            idx = xbmcgui.Dialog().select("Conjuntos de palabras clave", labels)
            if idx < 0:
                return
            chosen_set = sets[idx]
            sub_options = [
                "Ver palabras ({})".format(len(chosen_set["keywords"])),
                "Añadir más palabras",
            ]
            if not chosen_set["is_builtin"]:
                sub_options.append("Eliminar conjunto")
            sub = xbmcgui.Dialog().select(chosen_set["name"], sub_options)
            if sub == 0:
                xbmcgui.Dialog().ok(chosen_set["name"], "\n".join(chosen_set["keywords"]))
            elif sub == 1:
                extra = []
                while True:
                    word = (xbmcgui.Dialog().input(
                        "Nueva palabra para '{}' (vacío para terminar)".format(chosen_set["name"]),
                        type=xbmcgui.INPUT_ALPHANUM,
                    ) or "").strip()
                    if not word:
                        break
                    extra.append(word)
                if extra:
                    repo.add_words_to_keyword_set(chosen_set["name"], extra)
                    notify("Conjunto '{}' actualizado.".format(chosen_set["name"]))
            elif sub == 2 and not chosen_set["is_builtin"]:
                if xbmcgui.Dialog().yesno(
                    "Eliminar conjunto",
                    "¿Eliminar el conjunto '{}'?".format(chosen_set["name"]),
                ):
                    repo.delete_keyword_set(chosen_set["name"])
                    notify("Conjunto eliminado.")
    except Exception as exc:
        log("Error al gestionar palabras clave: {}".format(exc), xbmc.LOGERROR)
        notify("Error en palabras clave: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


class _QRInviteDialog(xbmcgui.WindowDialog):
    """Simple Kodi overlay showing a scannable QR code for a Telegram invite."""

    def __init__(self, image_path, url, source_channel):
        super().__init__()
        self.mark_dismissed = False
        # Centered coordinates on Kodi's 1280x720 virtual grid.
        self.addControl(xbmcgui.ControlLabel(
            240, 40, 800, 40,
            "Escanea este QR con el móvil para abrir la invitación en Telegram",
            alignment=2,
        ))
        self.addControl(xbmcgui.ControlImage(440, 100, 400, 400, image_path))
        self.addControl(xbmcgui.ControlLabel(
            180, 520, 920, 35,
            "{}  (desde {})".format(url, source_channel or "Telegram"),
            alignment=2,
        ))
        self.btn_close = xbmcgui.ControlButton(
            360, 580, 240, 50, "Cerrar", alignment=2 | 4
        )
        self.btn_dismiss = xbmcgui.ControlButton(
            680, 580, 280, 50, "Marcar como revisada", alignment=2 | 4
        )
        self.addControl(self.btn_close)
        self.addControl(self.btn_dismiss)
        self.btn_close.controlRight(self.btn_dismiss)
        self.btn_dismiss.controlLeft(self.btn_close)
        self.setFocus(self.btn_close)

    def onControl(self, control):
        if control == self.btn_dismiss:
            self.mark_dismissed = True
            self.close()
        elif control == self.btn_close:
            self.close()

    def onAction(self, action):
        # Close on Backspace / Escape / NavBack
        if action.getId() in (9, 10, 92, 110):
            self.close()


def show_match_schedule(team_only=False, match_id="", unmatched_only=False, today_only=False):
    """Show fixtures (optionally today only), an unmatched-source list, or one fixture detail."""
    from resources.lib.broadcast_schedule import fetch_spanish_broadcasts, is_spanish_channel, retain_future_broadcasts
    from resources.lib.match_schedule import (
        broadcast_matches_event,
        broadcast_stream_matches_event,
        candidates_without_event_match,
        fetch_upcoming_matches,
        matching_stream_candidates,
        matching_unverified_candidates,
        matches_on_local_date,
        team_name_matches_filter,
    )
    from resources.lib.official_broadcasters import official_broadcaster_page
    from resources.lib.quality_checker import check_stream
    from resources.lib.sports_channel_catalog import (
        channel_names_match,
        fetch_sports_channels,
        is_http_media_candidate_url,
    )
    from resources.lib.third_party_m3u import fetch_event_candidates, is_known_stale_source
    from resources.lib.threecat_live import fetch_esport3_stream
    from resources.lib.watchfooty_api import fetch_watchfooty_candidates
    config = load_config(ADDON)
    club = config.get("football_club") or "FC Barcelona"
    # Keep the complete club identity. team_name_matches_filter normalizes FC/CF aliases.
    team_filter = club if team_only else ""

    progress = xbmcgui.DialogProgress()
    initial_message = (
        "Cargando el partido seleccionado…"
        if match_id else "Comprobando partidos con emisiones disponibles…"
    )
    progress.create("MatchFinder", initial_message)
    try:
        matches = fetch_upcoming_matches(
            team_filter=team_filter,
            timeout=10,
            cache_dir=os.path.dirname(config["channel_db_path"]),
        )
        # Enforce the selected club locally as a second guard.
        if team_only:
            matches = [
                match for match in matches
                if any(
                    team_name_matches_filter(name, club)
                    for name in (match.get("home_team") or "", match.get("away_team") or "")
                    if name
                )
            ]
        # The "today" view keeps only the device-local calendar day. The detail
        # screen looks the fixture up in the complete agenda, so it never depends
        # on the clock crossing midnight while a match is open.
        if today_only and not match_id:
            matches = matches_on_local_date(matches)
        # A detail screen must resolve and process only the requested fixture.
        # The ESPN month cache supplies its identity; all source lookups below are
        # then scoped to this one event instead of scanning the complete agenda.
        selected_match = None
        if match_id:
            selected_match = next(
                (row for row in matches if str(row.get("id") or "") == str(match_id)),
                None,
            )
            if selected_match is None:
                notify("El partido ya no aparece en la agenda actual. Actualiza la lista.")
                xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
                return
            matches = [selected_match]
            home = selected_match.get("home_team") or "Local"
            away = selected_match.get("away_team") or "Visitante"
            progress.update(
                5,
                "Buscando emisiones para {} - {}…".format(home, away),
            )
            # TVEvents can reduce its parsed response to the selected home team;
            # exact home/away association is still enforced below.
            if not team_only:
                team_filter = home

        # The agenda is deliberately a lightweight view: do not query broadcasters,
        # channel catalogues, external playlists or stream validators until a fixture
        # is opened. Kodi's Back navigation can then return to this list immediately.
        if not match_id and not unmatched_only:
            xbmcplugin.setContent(HANDLE, "videos")
            for match in matches[:200]:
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
                add_item(
                    label,
                    action_url(
                        "match_detail",
                        match_id=match.get("id") or "",
                        team="1" if team_only else "",
                        today="1" if today_only else "",
                    ),
                    is_folder=True,
                )
            if not matches:
                if today_only:
                    message = "No hay partidos de hoy en las competiciones consultadas."
                else:
                    message = "No hay partidos en la agenda consultada."
                add_item(
                    message,
                    action_url(
                        "schedule",
                        team="1" if team_only else "",
                        today="1" if today_only else "",
                    ),
                    is_folder=False,
                )
            xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
            return

        # Sources are tied to the event by TVEvents broadcaster metadata.
        # This includes public sports-channel feeds and previously verified candidates.
        candidates = []
        linear_candidates = []

        # TVEvents supplies the match-to-broadcaster association; CCMA's own API
        # supplies the actual Esport3 HLS URL. A channel name alone is never playable.
        broadcast_cache = os.path.join(
            os.path.dirname(config["channel_db_path"]),
            "spanish_broadcasts.json",
        )
        try:
            broadcasts = fetch_spanish_broadcasts(
                cache_path=broadcast_cache,
                timeout=config.get("timeout", 10),
                team_filter=team_filter,
                include_all_channels=True,
            )
        except Exception as exc:
            broadcasts = []
            log("No se pudo consultar la asociación de emisiones españolas: {}".format(exc), xbmc.LOGWARNING)

        scheduled_cache = os.path.join(
            os.path.dirname(config["channel_db_path"]),
            "scheduled_broadcasts.json",
        )
        # Persist future announcements for rechecking at kickoff.
        # The schedule is not a playable item and is deliberately not listed here.
        scheduled_broadcasts = retain_future_broadcasts(
            broadcasts, cache_path=scheduled_cache
        )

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
                    and is_http_media_candidate_url(row.get("url"))
                ]
                for channel in matches_for_channel[:3]:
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
        if is_known_stale_source(external_playlist_url):
            log(
                "Se omite la lista DaddyLive archivada: su último commit de eventos es de 2025-09-21 y no coincide con los partidos actuales.",
                xbmc.LOGWARNING,
            )
            external_playlist_url = ""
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

        for match in matches:
            sources = matching_stream_candidates(match, candidates)
            if sources:
                grouped.append((match, sources))
            unverified = matching_unverified_candidates(match, pending_candidates)
            if unverified:
                unverified_grouped.append((match, unverified))

    finally:
        progress.close()

    xbmcplugin.setContent(HANDLE, "videos")

    # Los anuncios futuros se muestran como agenda, nunca como elementos reproducibles.
    # Cuando hay una fuente ya comprobada para ese encuentro, prevalece la entrada
    # reproducible y se evita duplicarla en la sección de programados.
    def event_key(row):
        return (
            str(row.get("home_team") or "").strip().casefold(),
            str(row.get("away_team") or "").strip().casefold(),
            str(row.get("kickoff_utc") or "").strip(),
        )

    playable_keys = {event_key(match) for match, _sources in grouped}
    visible_scheduled = [
        row for row in scheduled_broadcasts
        if row.get("schedule_state") in ("scheduled", "precheck", "awaiting_stream")
        and event_key(row) not in playable_keys
    ]

    unverified_keys = {event_key(match) for match, _sources in unverified_grouped}
    visible_scheduled = [
        row for row in visible_scheduled
        if event_key(row) not in unverified_keys
    ]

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
        for source in unmatched[:200]:
            source_label = source.get("source_channel") or "Fuente externa"
            item = xbmcgui.ListItem(
                label="[COLOR yellow]SIN ASOCIAR · NO VERIFICADA[/COLOR] · {} · {}".format(
                    source.get("title") or "Feed", source_label
                ),
                label2=source.get("url") or "URL no disponible",
            )
            item.setInfo("video", {
                "title": source.get("title") or source_label,
                "plot": "Fuente externa sin asociación demostrable a un partido de la agenda.\nURL publicada:\n{}".format(
                    source.get("url") or ""
                ),
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            item.addContextMenuItems([
                ("Mostrar dirección de vídeo", "RunPlugin({})".format(
                    action_url("show_candidate_url", url=source.get("url", ""), title=source_label)
                )),
            ])
            xbmcplugin.addDirectoryItem(
                HANDLE,
                action_url(
                    "play_candidate", url=source.get("url", ""),
                    title=source.get("title") or source_label,
                    source=source_label, legal="unknown", kind="direct_candidate",
                    referer=(source.get("http_headers") or {}).get("Referer", ""),
                    ua=(source.get("http_headers") or {}).get("User-Agent", ""),
                ),
                item, isFolder=False,
            )
        if not unmatched:
            add_item("No hay fuentes externas sin asociar.", action_url("schedule"), is_folder=False)
        xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
        return

    selected_key = event_key(selected_match)
    grouped = [(match, sources) for match, sources in grouped
               if str(match.get("id") or "") == str(match_id)]
    unverified_grouped = [(match, sources) for match, sources in unverified_grouped
                          if str(match.get("id") or "") == str(match_id)]
    visible_scheduled = [row for row in visible_scheduled if event_key(row) == selected_key]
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

    for row in visible_scheduled[:100]:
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
            # TVEvents publishes every broadcaster worldwide. For the Spanish
            # add-on, keep only linkable official platforms and Spain-tagged
            # channels instead of burying the useful links under 150 foreign rows.
            if not official and not is_spanish_channel(channel_name):
                continue
            channel_entries.append((channel_name, official))

        # Known official players first; announcements without a configured
        # player come after them and remain honest about missing URLs.
        channel_entries.sort(key=lambda entry: (
            0 if entry[1] and entry[1].get("url") else 1,
            entry[0].casefold(),
        ))
        channel_entries = channel_entries[:30]

        if not channel_entries:
            add_item(
                "{} · {} · {} - {} · Sin emisor en España anunciado".format(
                    state_label, when, home, away
                ),
                action_url(
                    "scheduled_info", home=home, away=away, when=when,
                    channels="Sin emisor en España", state=state_label,
                    team="1" if team_only else "",
                    today="1" if today_only else "",
                ),
                is_folder=False,
            )
            continue

        # A match detail page lists each announced broadcaster separately.
        # Its official destination is opened only when the user selects that channel.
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
            xbmcplugin.addDirectoryItem(HANDLE, target, item, isFolder=False)

    # Los canales lineales se ofrecen como canales, nunca como streams propios del partido.
    for match, sources in linear_grouped[:100]:
        when = match.get("kickoff_local") or "EN DIRECTO"
        for source in sources:
            source_label = source.get("source_channel") or "Canal de televisión"
            item = xbmcgui.ListItem(
                label="[COLOR yellow]CANAL LINEAL · CANDIDATA SIN VERIFICAR[/COLOR] · {} · {}".format(
                    match.get("name") or "Partido", source_label
                )
            )
            item.setInfo("video", {
                "title": "{} — {}".format(match.get("name") or "Partido", source_label),
                "plot": (
                    "{} vs {}\n{}\nCanal: {}\nDirección del canal en directo:\n{}\n"
                    "Esta dirección corresponde al canal lineal, no a una señal individual del encuentro. "
                    "Puede estar emitiendo otra programación aunque el calendario anuncie este partido."
                ).format(
                    match.get("home_team") or "", match.get("away_team") or "",
                    when, source_label, source.get("url") or "",
                ),
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            item.addContextMenuItems([
                ("Mostrar dirección del canal", "RunPlugin({})".format(
                    action_url("show_candidate_url", url=source.get("url", ""), title=source_label)
                )),
            ])
            xbmcplugin.addDirectoryItem(
                HANDLE,
                action_url(
                    "play_candidate", url=source.get("url", ""),
                    title=match.get("name") or source_label,
                    source=source_label, legal="unknown", kind="linear_channel",
                    referer=(source.get("http_headers") or {}).get("Referer", ""),
                    ua=(source.get("http_headers") or {}).get("User-Agent", ""),
                ),
                item, isFolder=False,
            )

    for match, sources in unverified_grouped[:100]:
        when = "EN DIRECTO" if match.get("state") == "in" else (match.get("kickoff_local") or "Próximo")
        match_label = "{} · {} — {}".format(
            when, match.get("league") or "Fútbol", match.get("name") or "Partido"
        )
        for source in sources:
            source_label = source.get("source_channel") or source.get("title") or "Fuente de terceros"
            source_status = "PÁGINA EXTERNA · ABRIR NAVEGADOR" if source.get("url_kind") == "player_page" else "NO VERIFICADA"
            candidate_url = str(source.get("url") or "").strip()
            # Keep the actual address in Kodi's primary label: some skins hide label2.
            item = xbmcgui.ListItem(
                label="{} · {} · {} · {}".format(
                    source_status, match_label, source_label,
                    candidate_url or "URL no disponible",
                ),
                label2=candidate_url or "URL no disponible",
            )
            item.setInfo("video", {
                "title": "{} — {}".format(match.get("name") or "Partido", source_label),
                "plot": (
                    "{} vs {}\n{}\nFuente: {}\n"
                    "Dirección de vídeo candidata (sin verificar):\n{}\n"
                    "Dirección publicada por el módulo; no verificada técnicamente. "
                    "La URL puede ser una página de reproductor y no un medio directo. "
                    "No se ha comprobado antes de mostrarla; se revisará al seleccionarla."
                ).format(
                    match.get("home_team") or "", match.get("away_team") or "",
                    match.get("kickoff_local") or "", source.get("source_channel") or source_label,
                    source.get("url") or "",
                ),
                "mediatype": "video",
            })
            if source.get("url_kind") != "player_page":
                item.setProperty("IsPlayable", "true")
            if source.get("url_kind") == "player_page":
                item.addContextMenuItems([
                    ("Mostrar dirección externa", "RunPlugin({})".format(
                        action_url("show_candidate_url", url=source.get("url", ""), title=source_label)
                    )),
                ])
                target_url = action_url("open_external_candidate", url=source.get("url", ""), title=source_label, legal=source.get("legal_status", "unknown"))
            else:
                item.addContextMenuItems([
                    ("Mostrar dirección de vídeo", "RunPlugin({})".format(
                        action_url("show_candidate_url", url=source.get("url", ""), title=source_label)
                    )),
                ])
                target_url = action_url(
                    "play_candidate", url=source.get("url", ""),
                    title=match.get("name") or source_label,
                    source=source.get("source_channel", ""),
                    legal=source.get("legal_status", "unknown"),
                    kind=source.get("url_kind", "unknown"),
                    referer=(source.get("http_headers") or {}).get("Referer", ""),
                    ua=(source.get("http_headers") or {}).get("User-Agent", ""),
                )
            xbmcplugin.addDirectoryItem(HANDLE, target_url, item, isFolder=False)

    for match, sources in grouped[:100]:
        when = "EN DIRECTO" if match.get("state") == "in" else (match.get("kickoff_local") or "Próximo")
        match_label = "{} · {} — {}".format(
            when,
            match.get("league") or "Fútbol",
            match.get("name") or "Partido",
        )
        for source in sources:
            source_label = source.get("title") or source.get("source_channel") or "Fuente directa"
            item = xbmcgui.ListItem(
                label="{} · {}".format(match_label, source_label),
                label2=source.get("url") or "URL no disponible",
            )
            item.setInfo("video", {
                "title": "{} — {}".format(match.get("name") or "Partido", source_label),
                "plot": "{} vs {}\n{}\nFuente: {}\nDirección de vídeo comprobada:\n{}".format(
                    match.get("home_team") or "",
                    match.get("away_team") or "",
                    match.get("kickoff_local") or "",
                    source.get("source_channel") or source_label,
                    source.get("url") or "",
                ),
                "mediatype": "video",
            })
            item.setProperty("IsPlayable", "true")
            item.addContextMenuItems([
                ("Mostrar dirección de vídeo", "RunPlugin({})".format(
                    action_url(
                        "show_candidate_url",
                        url=source.get("url", ""),
                        title=source_label,
                    )
                )),
            ])
            xbmcplugin.addDirectoryItem(
                HANDLE,
                action_url(
                    "play_candidate",
                    url=source.get("url", ""),
                    title=match.get("name") or source_label,
                    source=source.get("source_channel", ""),
                ),
                item,
                isFolder=False,
            )

    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)



def show_invites():
    config = load_config(ADDON)
    repo = ChannelRepository(config["channel_db_path"])
    invites = repo.list_invites(status="pending_user")
    if not invites:
        notify("No hay invitaciones privadas pendientes.")
        return
    labels = [
        "{} (desde {})".format(inv["url"], inv["source_channel"] or "Telegram")
        for inv in invites
    ]
    idx = xbmcgui.Dialog().select(
        "Invitaciones privadas — elige una para mostrar su QR",
        labels,
    )
    if idx < 0:
        return
    inv = invites[idx]
    qr_path = os.path.join(
        os.path.dirname(config["channel_db_path"]),
        "invite_qr_{}.png".format(inv["invite_hash"][:10]),
    )
    from resources.lib.qr_helper import generate_qr_png
    generated = generate_qr_png(inv["url"], qr_path)
    if generated:
        dialog = _QRInviteDialog(generated, inv["url"], inv.get("source_channel", ""))
        dialog.doModal()
        dismissed = dialog.mark_dismissed
        del dialog
        if dismissed:
            repo.dismiss_invite(inv["invite_hash"])
            notify("Invitación marcada como revisada.")
        return

    if xbmcgui.Dialog().yesno(
        "Invitación privada",
        "MatchFinder no entra automáticamente en grupos privados.\n"
        "Enlace: {}\n\n¿Marcar esta invitación como revisada?".format(inv["url"]),
    ):
        repo.dismiss_invite(inv["invite_hash"])
        notify("Invitación marcada como revisada.")


def add_channel(candidate=False):
    identifier = _prompt_channel("Nombre público, @usuario o enlace t.me")
    if not identifier:
        return
    try:
        name = xbmcgui.Dialog().input("Nombre descriptivo (opcional)") or ""
        repo = repository()
        if candidate:
            repo.add_candidate(identifier, name, "manual")
            notify("Canal añadido/actualizado en pendientes.")
        else:
            repo.add_channel(identifier, name, "manual")
            notify("Canal añadido/actualizado en la lista activa.")
    except Exception as exc:
        notify("No se pudo añadir: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def discover_channels_interactive():
    config = load_config(ADDON)
    if not config["api_id"] or not config["api_hash"] or not config["phone"]:
        notify("Configura api_id, api_hash y teléfono en Ajustes.", icon=xbmcgui.NOTIFICATION_WARNING)
        ADDON.openSettings()
        return

    repo = ChannelRepository(config["channel_db_path"])
    sets = repo.list_keyword_sets()
    labels = ["{} ({} palabras)".format(s["name"], len(s["keywords"])) for s in sets]
    custom_option_index = len(labels)
    labels.append("+ Personalizadas (crear conjunto palabra a palabra)")
    preselect = [idx for idx, s in enumerate(sets) if s["enabled"]]

    selected_sets = xbmcgui.Dialog().multiselect(
        "Elige los conjuntos de palabras clave",
        labels,
        preselect=preselect,
    )
    if not selected_sets:
        return

    keywords = []
    for idx in selected_sets:
        if idx == custom_option_index:
            created = _create_custom_keyword_set(repo)
            if created:
                keywords.extend(created["keywords"])
        else:
            keywords.extend(sets[idx]["keywords"])

    unique_keywords = []
    seen = set()
    for word in keywords:
        key = word.casefold()
        if key not in seen:
            seen.add(key)
            unique_keywords.append(word)
    if not unique_keywords:
        return

    default_min = str(config.get("min_subscribers", 5000))
    raw_min = xbmcgui.Dialog().input(
        "Mínimo de suscriptores por canal",
        defaultt=default_min,
        type=xbmcgui.INPUT_NUMERIC,
    )
    if raw_min == "":
        return
    try:
        min_subscribers = max(0, int(raw_min))
    except ValueError:
        min_subscribers = config.get("min_subscribers", 5000)

    from resources.lib.telegram_client import TelegramError, TelegramSource
    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Buscando canales (mín. {} suscriptores)…".format(min_subscribers))
    client = None
    try:
        client = TelegramSource(config, gui=xbmcgui, interactive=True)
        results = client.search_channels(
            unique_keywords,
            limit_per_keyword=20,
            min_subscribers=min_subscribers,
        )
    except TelegramError as exc:
        log("Telegram: {}".format(exc), xbmc.LOGERROR)
        notify(str(exc), icon=xbmcgui.NOTIFICATION_ERROR)
        return
    except Exception as exc:
        log("Error buscando canales: {}".format(exc), xbmc.LOGERROR)
        notify("Error: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)
        return
    finally:
        if client:
            client.close()
        progress.close()

    if not results:
        notify("No se encontraron canales con al menos {} suscriptores.".format(min_subscribers))
        return

    existing_ids = {ch["identifier"] for ch in repo.list_channels()}
    result_labels = [
        "{} (@{}) — {} suscr.{}".format(
            item["display_name"],
            item["identifier"],
            item["subscribers"],
            " [ya guardado]" if item["identifier"] in existing_ids else "",
        )
        for item in results
    ]
    selected_indices = xbmcgui.Dialog().multiselect(
        "Selecciona los canales a guardar/actualizar ({} encontrados)".format(len(results)),
        result_labels,
    )
    if not selected_indices:
        return

    for idx in selected_indices:
        item = results[idx]
        repo.add_channel(
            item["identifier"],
            item["display_name"],
            "search",
            subscribers=item["subscribers"],
        )
    notify("{} canal(es) guardados o actualizados.".format(len(selected_indices)))


def manage_channel(channel):
    repo = repository()
    identifier = channel["identifier"]
    status = channel["status"]
    options = []
    if status == "pending":
        options.append("Verificar ahora")
    options.extend([
        "Quitar de favoritos" if channel.get("is_favorite") else "Añadir a favoritos",
        "Cambiar categoría",
        "Activar / restaurar",
        "Marcar como sospechoso",
        "Archivar",
        "Eliminar del catálogo",
        "Volver",
    ])
    selected = xbmcgui.Dialog().select(
        "{} — {} ({})".format(
            channel["display_name"] or identifier,
            STATUS_LABELS[status],
            CATEGORY_LABELS.get(channel.get("category", "OTRAS"), "Otras"),
        ),
        options,
    )
    if selected < 0 or options[selected] == "Volver":
        return
    selected_action = options[selected]
    try:
        if selected_action == "Verificar ahora":
            scan([identifier])
            return
        if selected_action in ("Añadir a favoritos", "Quitar de favoritos"):
            repo.set_favorite(identifier, not channel.get("is_favorite"))
        elif selected_action == "Cambiar categoría":
            change_category_dialog(identifier)
            return
        elif selected_action == "Activar / restaurar":
            repo.set_status(identifier, "active")
        elif selected_action == "Marcar como sospechoso":
            repo.set_status(identifier, "suspect")
        elif selected_action == "Archivar":
            repo.set_status(identifier, "archived")
        elif selected_action == "Eliminar del catálogo":
            if not xbmcgui.Dialog().yesno(
                "Eliminar canal", "¿Eliminar {} y su historial?".format(identifier)
            ):
                return
            repo.remove_channel(identifier)
        notify("Catálogo actualizado.")
    except Exception as exc:
        notify("No se pudo actualizar: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def _pick_and_manage(title, channels):
    if not channels:
        notify("No hay canales en este grupo.")
        return
    labels = []
    for channel in channels[:150]:
        label = channel["display_name"] or channel["identifier"]
        rate = channel["validity_rate"]
        subs = channel.get("subscribers") or 0
        subs_txt = " · {} suscr.".format(subs) if subs else ""
        suffix = " — {:.0f}% válidos".format(rate * 100) if rate is not None else ""
        labels.append("{} [{}]{}{}".format(label, STATUS_LABELS[channel["status"]], subs_txt, suffix))
    chosen = xbmcgui.Dialog().select(title, labels)
    if chosen >= 0:
        manage_channel(channels[chosen])


def manage_channels():
    try:
        repo = repository()
        all_channels = repo.list_channels()
        futbol_tg = [
            ch for ch in all_channels
            if ch.get("category") == "FUTBOL" or ch.get("source_type") in ("telegram", "manual")
        ]
        tdt_list = [ch for ch in all_channels if ch.get("category") == "TDT"]
        radio_list = [ch for ch in all_channels if ch.get("category") == "RADIOS"]
        other_list = [
            ch for ch in all_channels
            if ch.get("category") == "OTRAS" and ch.get("source_type") not in ("telegram", "manual")
        ]

        selected = xbmcgui.Dialog().select(
            "Gestión de canales — ¿qué quieres gestionar?",
            [
                "Canales de Fútbol / Telegram ({})".format(len(futbol_tg)),
                "Canales de TDT ({})".format(len(tdt_list)),
                "Emisoras de Radio ({})".format(len(radio_list)),
                "Otras cadenas ({})".format(len(other_list)),
                "Añadir canal de Telegram directamente a activos",
                "Añadir candidato de Telegram a pendientes",
                "Buscar canales en Telegram por palabras clave",
            ],
        )
        if selected == 0:
            _pick_and_manage("Canales de Fútbol / Telegram", futbol_tg)
        elif selected == 1:
            _pick_and_manage("Canales de TDT", tdt_list)
        elif selected == 2:
            _pick_and_manage("Emisoras de Radio", radio_list)
        elif selected == 3:
            _pick_and_manage("Otras cadenas", other_list)
        elif selected == 4:
            add_channel(False)
        elif selected == 5:
            add_channel(True)
        elif selected == 6:
            discover_channels_interactive()
    except Exception as exc:
        log("Error al gestionar canales: {}".format(exc), xbmc.LOGERROR)
        notify("Error en el catálogo: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)



def scan(channels_override=None, refresh_tdt_radios=False):
    from resources.lib.scanner import run_scan
    from resources.lib.telegram_client import TelegramError
    config = load_config(ADDON)
    if not config["api_id"] or not config["api_hash"] or not config["phone"]:
        notify("Configura api_id, api_hash y teléfono en Ajustes.", icon=xbmcgui.NOTIFICATION_WARNING)
        ADDON.openSettings()
        return

    repo = ChannelRepository(config["channel_db_path"])
    progress = xbmcgui.DialogProgress()
    heading = "Actualizando TDT y Radios…" if refresh_tdt_radios else "Buscando y verificando Fútbol…"
    progress.create("MatchFinder", heading)
    try:
        summary = run_scan(
            config,
            repo,
            gui=xbmcgui,
            interactive=True,
            channels_override=channels_override,
            refresh_tdt_radios=refresh_tdt_radios,
            on_progress=lambda pct, msg: progress.update(pct, msg),
            is_canceled=progress.iscanceled,
        )
        if summary.get("canceled"):
            return
        if summary.get("no_channels"):
            notify(
                "Sin canales ni palabras clave activas. Activa conjuntos en Palabras clave o añade canales.",
                icon=xbmcgui.NOTIFICATION_WARNING,
            )
            return

        national = summary.get("national") or []
        radios = summary.get("radios") or []
        futbol = summary.get("futbol") or []
        otras = summary.get("otras") or []
        failures = summary["failures"]
        removed_total = len(summary.get("removed_dead") or []) + len(summary.get("removed_stale") or [])
        rejections = summary.get("rejection_counts") or {}
        if national or radios or futbol or otras:
            parts = []
            if national:
                parts.append("{} TDT".format(len(national)))
            if radios:
                parts.append("{} RADIOS".format(len(radios)))
            if futbol:
                parts.append("{} FUTBOL".format(len(futbol)))
            if otras:
                parts.append("{} OTRAS".format(len(otras)))
            extras = []
            if removed_total:
                extras.append("{} eliminados".format(removed_total))
            scanned_count = summary.get("sources_scanned", 0)
            links_count = summary.get("links_found", 0)
            if scanned_count:
                extras.append("{} fuentes / {} enlaces examinados".format(scanned_count, links_count))
            if rejections:
                total_rej = sum(rejections.values())
                extras.append("{} enlaces descartados por ser páginas web/HTML, no emisiones".format(total_rej))
            suffix = " ({})".format(", ".join(extras)) if extras else ""
            notify("M3U lista: {}.{}".format(" + ".join(parts), suffix))
        elif failures:
            notify(
                "No se pudo leer {} canal(es); no se han marcado como inactivos.".format(len(failures)),
                icon=xbmcgui.NOTIFICATION_WARNING,
            )
        else:
            notify("No se ha encontrado ningún enlace HTTP/HLS accesible.")
    except TelegramError as exc:
        log("Telegram: {}".format(exc), xbmc.LOGERROR)
        notify(str(exc), icon=xbmcgui.NOTIFICATION_ERROR)
    except Exception as exc:
        log("Error durante la búsqueda: {}".format(exc), xbmc.LOGERROR)
        notify("Error: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)
    finally:
        progress.close()


def show_scheduled_info(home, away, when, channels, state, team_only=False, today_only=False):
    """Offer a real refresh instead of promising an automatic retry that never runs."""
    message = (
        "{} - {}\n{}\n\n"
        "La guía anuncia el encuentro, pero todavía no hay una URL de vídeo asociada. "
        "Los nombres de canales anunciados no son enlaces de reproducción.\n\n"
        "¿Quieres volver a consultar ahora la agenda y las fuentes?"
    ).format(home or "Local", away or "Visitante", when or "Hora por confirmar")
    if xbmcgui.Dialog().yesno("MatchFinder · {}".format(state or "Programado"), message):
        show_match_schedule(team_only=team_only, today_only=today_only)


def show_m3u_location():
    config = load_config(ADDON)
    xbmcgui.Dialog().ok(
        "MatchFinder",
        "TV: {}\nRadio: {}".format(config["tv_m3u_path"], config["radio_m3u_path"]),
    )


def run():
    global ADDON, HANDLE
    ADDON = xbmcaddon.Addon()
    HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
    params = {}
    if len(sys.argv) > 2 and sys.argv[2]:
        params = dict(parse_qsl(sys.argv[2].lstrip("?")))
    action = params.get("action")
    if action == "browse":
        browse_category(
            params.get("category", "TDT"),
            country=params.get("country", ""),
            region=params.get("region", ""),
            topic=params.get("topic", ""),
            page=int(params.get("page", "0") or "0"),
        )
    elif action == "explore_world":
        explore_worldwide(preset_category=params.get("category", ""), ask_query=False)
    elif action == "world_search":
        explore_worldwide(preset_category="", ask_query=True)
    elif action == "favorites":
        _render_channel_page(repository(), favorites_only=True, page=int(params.get("page", "0") or "0"))
    elif action == "play":
        play_channel(params.get("identifier", ""))
    elif action == "play_candidate":
        play_stream_candidate(params.get("url", ""), params.get("title", "Partido"), params.get("source", ""), use_easyproxy=params.get("easyproxy") == "1", legal_status=params.get("legal", "unknown"), url_kind=params.get("kind", "unknown"), referer=params.get("referer", ""), user_agent=params.get("ua", ""))
    elif action == "show_candidate_url":
        show_candidate_url(params.get("url", ""), params.get("title", "Fuente de vídeo"))
    elif action == "open_external_candidate":
        open_external_candidate(params.get("url", ""), params.get("title", "Fuente externa"), legal_status=params.get("legal", "unknown"))
    elif action == "scheduled_info":
        show_scheduled_info(
            params.get("home", ""), params.get("away", ""),
            params.get("when", ""), params.get("channels", ""),
            params.get("state", "Programado"),
            team_only=params.get("team") == "1",
            today_only=params.get("today") == "1",
        )
    elif action == "toggle_fav":
        toggle_favorite(params.get("identifier", ""))
    elif action == "change_cat":
        change_category_dialog(params.get("identifier", ""))
    elif action == "channel_menu":
        ch = repository().get_channel(params.get("identifier", ""))
        if ch:
            manage_channel(ch)
    elif action == "tv_menu":
        tv_menu()
    elif action == "radio_menu":
        radio_menu()
    elif action == "football_menu":
        football_menu()
    elif action == "export_catalogs":
        export_catalog_m3us(refresh=params.get("refresh") == "1")
    elif action == "admin":
        admin_menu()
    elif action == "scan":
        scan(refresh_tdt_radios=False)
    elif action == "schedule":
        show_match_schedule(
            team_only=params.get("team") == "1",
            today_only=params.get("today") == "1",
        )
    elif action == "match_detail":
        show_match_schedule(
            team_only=params.get("team") == "1",
            match_id=params.get("match_id", ""),
            today_only=params.get("today") == "1",
        )
    elif action == "unmatched_sources":
        show_match_schedule(unmatched_only=True)
    elif action == "refresh_tdt":
        scan(refresh_tdt_radios=True)
    elif action == "discover":
        discover_channels_interactive()
    elif action == "keywords":
        manage_keyword_sets()
    elif action == "invites":
        show_invites()
    elif action == "show":
        show_m3u_location()
    elif action == "settings":
        ADDON.openSettings()
    elif action == "channels":
        manage_channels()
    else:
        main_menu()


if __name__ == "__main__":
    run()
