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

# Source addresses are rendered only when explicitly enabled and authorized.
MATCH_SOURCE_URLS_VISIBLE = True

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
    from resources.lib.navigation_ui import render_main_menu
    render_main_menu(add_item, action_url, lambda: xbmcplugin.endOfDirectory(HANDLE))


def tv_menu():
    from resources.lib.navigation_ui import render_tv_menu
    render_tv_menu(add_item, action_url, lambda: xbmcplugin.endOfDirectory(HANDLE))


def radio_menu():
    from resources.lib.navigation_ui import render_radio_menu
    render_radio_menu(add_item, action_url, lambda: xbmcplugin.endOfDirectory(HANDLE))


def football_menu():
    from resources.lib.navigation_ui import render_football_menu
    config = load_config(ADDON)
    render_football_menu(
        add_item, action_url, lambda: xbmcplugin.endOfDirectory(HANDLE),
        config.get("football_club") or "FC Barcelona",
    )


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

    from resources.lib.catalog_export_service import build_catalog_entries
    tv_entries, radio_entries = build_catalog_entries(repo.list_channels())

    write_m3u(config["tv_m3u_path"], tv_entries)
    write_m3u(config["radio_m3u_path"], radio_entries)
    notify("Listas actualizadas: {} canales de TV y {} emisoras.".format(len(tv_entries), len(radio_entries)))


def admin_menu():
    from resources.lib.navigation_ui import render_admin_menu
    render_admin_menu(add_item, action_url, lambda: xbmcplugin.endOfDirectory(HANDLE))


# --- Hierarchical browsing (Category -> Country -> Region / Topic -> Paginated channels) ---

def browse_category(category, country="", region="", topic="", page=0):
    from resources.lib.channel_browse_ui import browse_category as render_browse_category
    render_browse_category(
        repository(), category, country, region, topic, page,
        add_item=add_item,
        action_url=action_url,
        end_directory=lambda: xbmcplugin.endOfDirectory(HANDLE),
        render_channel_page=_render_channel_page,
    )
def _render_channel_page(repo, category="", country="", region="", topic="", favorites_only=False, page=0):
    from resources.lib.channel_list_ui import render_channel_page
    render_channel_page(
        repo, category, country, region, topic, favorites_only, page,
        page_size=PAGE_SIZE,
        add_item=add_item,
        action_url=action_url,
        end_directory=lambda: xbmcplugin.endOfDirectory(HANDLE),
        channel_label=_channel_label,
    )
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


def toggle_favorite(identifier):
    from resources.lib.channel_management_ui import toggle_favorite as apply_favorite
    apply_favorite(
        repository(), identifier, notify,
        lambda: xbmc.executebuiltin("Container.Refresh"),
    )


def change_category_dialog(identifier):
    from resources.lib.channel_management_ui import change_category_dialog as render_category_dialog
    render_category_dialog(
        repository(), identifier, CATEGORIES, CATEGORY_LABELS, TOPICS,
        lambda heading, options: xbmcgui.Dialog().select(heading, options),
        notify,
        lambda: xbmc.executebuiltin("Container.Refresh"),
    )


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
    from resources.lib.keyword_set_ui import create_custom_keyword_set
    return create_custom_keyword_set(
        repo,
        lambda heading: xbmcgui.Dialog().input(heading, type=xbmcgui.INPUT_ALPHANUM),
        lambda message, level="info": notify(
            message,
            icon={
                "warning": xbmcgui.NOTIFICATION_WARNING,
                "error": xbmcgui.NOTIFICATION_ERROR,
            }.get(level, xbmcgui.NOTIFICATION_INFO),
        ),
    )


def manage_keyword_sets():
    from resources.lib.keyword_management_ui import manage_keyword_sets as manage_sets
    dialog = xbmcgui.Dialog()
    manage_sets(
        repository(),
        dialog,
        lambda message, level="info": notify(
            message,
            icon={
                "warning": xbmcgui.NOTIFICATION_WARNING,
                "error": xbmcgui.NOTIFICATION_ERROR,
            }.get(level, xbmcgui.NOTIFICATION_INFO),
        ),
        lambda message: log(message, xbmc.LOGERROR),
        input_type=xbmcgui.INPUT_ALPHANUM,
    )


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
    from resources.lib.match_schedule_controller import configure, show_match_schedule as render_schedule
    configure(globals())
    return render_schedule(team_only, match_id, unmatched_only, today_only)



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

    from resources.lib.channel_discovery_service import deduplicate_keywords
    unique_keywords = deduplicate_keywords(keywords)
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

    from resources.lib.channel_discovery_service import build_discovery_result_labels
    existing_ids = {ch["identifier"] for ch in repo.list_channels()}
    result_labels = build_discovery_result_labels(results, existing_ids)
    selected_indices = xbmcgui.Dialog().multiselect(
        "Selecciona los canales a guardar/actualizar ({} encontrados)".format(len(results)),
        result_labels,
    )
    if not selected_indices:
        return

    from resources.lib.channel_discovery_service import save_selected_discovery_channels
    saved_count = save_selected_discovery_channels(repo, results, selected_indices)
    notify("{} canal(es) guardados o actualizados.".format(saved_count))


def manage_channel(channel):
    from resources.lib.channel_management_ui import manage_channel_dialog
    manage_channel_dialog(
        channel,
        repository(),
        xbmcgui.Dialog(),
        CATEGORY_LABELS,
        notify,
        lambda message: notify(message, icon=xbmcgui.NOTIFICATION_ERROR),
        scan,
        change_category_dialog,
    )


def manage_channels():
    try:
        from resources.lib.channel_management_ui import manage_channels_menu
        manage_channels_menu(
            repository(),
            xbmcgui.Dialog(),
            notify,
            manage_channel,
            add_channel,
            discover_channels_interactive,
        )
    except Exception as exc:
        log("Error al gestionar canales: {}".format(exc), xbmc.LOGERROR)
        notify("Error en el catálogo: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)



def scan(channels_override=None, refresh_tdt_radios=False):
    from resources.lib.scanner import run_scan
    from resources.lib.scan_controller import execute_scan_dialog

    config = load_config(ADDON)
    repo_factory = lambda: ChannelRepository(config["channel_db_path"])
    return execute_scan_dialog(
        config,
        repo_factory,
        run_scan,
        xbmcgui.DialogProgress,
        notify,
        ADDON.openSettings,
        gui=xbmcgui,
        warning_icon=xbmcgui.NOTIFICATION_WARNING,
        error_icon=xbmcgui.NOTIFICATION_ERROR,
        logger=log,
        error_level=xbmc.LOGERROR,
        channels_override=channels_override,
        refresh_tdt_radios=refresh_tdt_radios,
    )


def show_scheduled_info(home, away, when, channels, state, team_only=False, today_only=False):
    """Offer a real refresh instead of promising an automatic retry that never runs."""
    from resources.lib.match_schedule_ui import confirm_scheduled_refresh

    if confirm_scheduled_refresh(xbmcgui.Dialog(), home, away, when, state):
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
        play_stream_candidate(params.get("url", ""), params.get("title", "Partido"), params.get("source", ""), use_easyproxy=params.get("easyproxy") == "1", legal_status=params.get("legal", "authorized"), url_kind=params.get("kind", "unknown"), referer=params.get("referer", ""), user_agent=params.get("ua", ""))
    elif action == "show_candidate_url":
        show_candidate_url(params.get("url", ""), params.get("title", "Fuente de vídeo"))
    elif action == "open_external_candidate":
        open_external_candidate(params.get("url", ""), params.get("title", "Fuente externa"), legal_status=params.get("legal", "authorized"))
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
