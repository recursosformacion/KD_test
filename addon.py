# -*- coding: utf-8 -*-
"""Kodi entry point for MatchFinder — worldwide TV, Radio, Football & Other catalogue."""
import os
import sys

# Must be set before any module imports asyncio (see telegram_client.py).
sys.modules["_asyncio"] = None
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib.catalog_sources import CatalogRegistry
from resources.lib.classifier import CATEGORIES, CATEGORY_LABELS, TOPICS
from resources.lib.config import load_config
from resources.lib.match_schedule import fetch_upcoming_matches, matching_stream_candidates, broadcast_matches_event, broadcast_stream_matches_event
from resources.lib.threecat_live import fetch_esport3_stream
from resources.lib.quality_checker import check_stream
from resources.lib.broadcast_schedule import fetch_spanish_broadcasts, retain_future_broadcasts
from resources.lib.sports_channel_catalog import fetch_sports_channels, channel_names_match, is_http_media_candidate_url
from resources.lib.m3u_writer import write_m3u
from resources.lib.national_tv import fetch_spanish_national_channels, fetch_spanish_radio_channels
from resources.lib.qr_helper import generate_qr_png
from resources.lib.scanner import run_scan
from resources.lib.storage.channel_repository import ChannelRepository
from resources.lib.telegram_client import TelegramError, TelegramSource
from resources.lib.utils import log

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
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
    add_item("Partidos de {}".format(club), action_url("schedule", team="1"), is_folder=True)
    add_item("Todos los partidos", action_url("schedule"), is_folder=True)
    xbmcplugin.endOfDirectory(HANDLE)


def export_catalog_m3us(refresh=False):
    """Refresh Spanish free-to-air catalogues if requested and write TV/Radio separately."""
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



def play_stream_candidate(url, title="Partido", source_channel=""):
    """Recheck the direct media URL immediately before starting Kodi playback."""
    if not url or not url.lower().startswith(("http://", "https://")):
        notify("La fuente no tiene una dirección de vídeo válida.", icon=xbmcgui.NOTIFICATION_WARNING)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return

    result = check_stream(url, timeout=load_config(ADDON).get("timeout", 10))
    if not result.get("ok") or result.get("availability") not in ("hls", "direct_stream"):
        try:
            repository().upsert_stream_candidate(
                url,
                title=title,
                source_channel=source_channel,
                category="FUTBOL",
                availability=result.get("availability") or "unavailable",
                error=result.get("error") or "La comprobación previa a la reproducción ha fallado.",
            )
        except Exception as exc:
            log("No se pudo actualizar el estado de la fuente {}: {}".format(url, exc), xbmc.LOGWARNING)
        notify("La fuente ya no entrega vídeo reproducible. Se ha descartado.", icon=xbmcgui.NOTIFICATION_WARNING)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        xbmc.executebuiltin("Container.Refresh")
        return

    playable_url = result.get("url") or url
    if source_channel != "3Cat Esport3":
        try:
            repository().upsert_stream_candidate(
                url,
                title=title,
                source_channel=source_channel,
                category="FUTBOL",
                availability=result["availability"],
                error="",
            )
        except Exception as exc:
            log("No se pudo actualizar la comprobación de {}: {}".format(url, exc), xbmc.LOGWARNING)

    item = xbmcgui.ListItem(path=playable_url)
    item.setLabel(title)
    item.setInfo("video", {"title": title, "mediatype": "video"})
    item.setProperty("IsPlayable", "true")
    xbmcplugin.setResolvedUrl(HANDLE, True, item)


def show_candidate_url(url, title="Fuente de vídeo"):
    """Display the exact direct media address associated with a playable item."""
    if not url:
        notify("Esta fuente no tiene una dirección de vídeo.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    xbmcgui.Dialog().ok(title, url)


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


def show_match_schedule(team_only=False):
    """Show only match/source pairs tied to structured event data and verified media."""
    config = load_config(ADDON)
    club = config.get("football_club") or "FC Barcelona"
    team_filter = club.replace("FC ", "").strip() if team_only else ""

    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Comprobando partidos con emisiones disponibles…")
    try:
        matches = fetch_upcoming_matches(team_filter=team_filter, timeout=10)
        # Sources are tied to the event by TVEvents broadcaster metadata.
        # This includes public sports-channel feeds and previously verified candidates.
        candidates = []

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
                        candidates.append({
                            "title": "{} — Esport3".format(match.get("name") or "Partido"),
                            "source_channel": "3Cat Esport3",
                            "url": checked.get("url") or live_url,
                            "status": "active",
                            "availability": "hls",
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
                    try:
                        result = check_stream(url, timeout=config.get("timeout", 10))
                        if (
                            not result.get("ok")
                            or result.get("availability") not in ("hls", "direct_stream")
                            or not is_http_media_candidate_url(result.get("url") or url)
                        ):
                            continue
                        title = "{} — {}".format(
                            match.get("name") or "{} - {}".format(
                                match.get("home_team") or "", match.get("away_team") or ""
                            ),
                            channel.get("name") or announced_channel,
                        )
                        saved = repo.upsert_stream_candidate(
                            result.get("url") or url,
                            title=title,
                            source_channel="iptv-org · {}".format(channel.get("name") or announced_channel),
                            category="FUTBOL",
                            availability=result.get("availability"),
                            error="",
                            auto_activate=True,
                        )
                        candidates.append({
                            "title": title,
                            "source_channel": saved.get("source_channel") or "iptv-org",
                            "url": result.get("url") or url,
                            "status": saved.get("status") or "active",
                            "availability": result.get("availability"),
                        })
                    except Exception as exc:
                        log("No se pudo comprobar el canal deportivo {}: {}".format(
                            channel.get("name") or announced_channel, exc), xbmc.LOGDEBUG)

        # Reuse previously verified discoveries from all scanner/manual origins,
        # not just the Esport3 resolver. Recheck only candidates that identify both teams.
        try:
            saved_candidates = repo.list_stream_candidates(
                category="FUTBOL", status="active", limit=2000
            )
            # Saved candidates may have come from manual or Telegram discovery.
            # Recheck public HTTP(S) candidates regardless of host; the quality checker
            # rejects private-network destinations and unsafe redirects.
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
                    try:
                        result = check_stream(url, timeout=config.get("timeout", 10))
                        if (
                            not result.get("ok")
                            or result.get("availability") not in ("hls", "direct_stream")
                            or not is_http_media_candidate_url(result.get("url") or url)
                        ):
                            repo.upsert_stream_candidate(
                                url,
                                title=saved.get("title") or "",
                                source_channel=saved.get("source_channel") or "",
                                category="FUTBOL",
                                availability=result.get("availability") or "unavailable",
                                error=result.get("error") or "La comprobación actual no confirma vídeo reproducible.",
                            )
                            continue
                        candidates.append({
                            "title": saved.get("title") or "",
                            "source_channel": saved.get("source_channel") or "",
                            "url": result.get("url") or url,
                            "status": "active",
                            "availability": result.get("availability"),
                        })
                    except Exception as exc:
                        log("No se pudo revalidar una fuente guardada: {}".format(exc), xbmc.LOGDEBUG)
        except Exception as exc:
            log("No se pudieron recuperar las fuentes de fútbol guardadas: {}".format(
                exc), xbmc.LOGWARNING)

        grouped = []
        for match in matches:
            sources = matching_stream_candidates(match, candidates)
            if sources:
                grouped.append((match, sources))

        playable_ids = {str(match.get("id") or "") for match, _sources in grouped}
        scheduled_rows = []
        for broadcast in scheduled_broadcasts:
            match = next(
                (event for event in matches if broadcast_matches_event(broadcast, event)),
                None,
            )
            # Keep the TV schedule independently of the scoreboard provider:
            # a valid broadcast announcement must not disappear just because
            # ESPN has not published that fixture (or its league is not indexed).
            if not match:
                match = {
                    "id": str(broadcast.get("id") or ""),
                    "name": "{} - {}".format(
                        broadcast.get("home_team") or "",
                        broadcast.get("away_team") or "",
                    ).strip(" -"),
                    "home_team": broadcast.get("home_team") or "",
                    "away_team": broadcast.get("away_team") or "",
                    "league": broadcast.get("league") or "Fútbol",
                    "kickoff_utc": broadcast.get("kickoff_utc") or "",
                    "kickoff_local": broadcast.get("kickoff_local") or "",
                    "state": "in" if broadcast.get("schedule_state") == "awaiting_stream" else "pre",
                }
            if str(match.get("id") or "") in playable_ids:
                continue
            scheduled_rows.append((match, broadcast))
    finally:
        progress.close()

    xbmcplugin.setContent(HANDLE, "videos")
    if not grouped and not scheduled_rows:
        notify("No hay partidos con emisiones reproducibles ni retransmisiones futuras anunciadas.")
        xbmcplugin.endOfDirectory(HANDLE)
        return

    for match, sources in grouped[:100]:
        when = "EN DIRECTO" if match.get("state") == "in" else (match.get("kickoff_local") or "Próximo")
        match_label = "{} · {} — {}".format(
            when,
            match.get("league") or "Fútbol",
            match.get("name") or "Partido",
        )
        for source in sources:
            source_label = source.get("title") or source.get("source_channel") or "Fuente directa"
            item = xbmcgui.ListItem(label="{} · {}".format(match_label, source_label))
            item.setInfo("video", {
                "title": "{} — {}".format(match.get("name") or "Partido", source_label),
                "plot": "{} vs {}\\n{}\\nFuente: {}\\nDirección de vídeo comprobada:\\n{}".format(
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

    for match, broadcast in scheduled_rows[:100]:
        channels = " · ".join(broadcast.get("channels") or []) or "Canal anunciado"
        schedule_state = broadcast.get("schedule_state") or "scheduled"
        state_label = "COMPROBANDO EMISIÓN" if schedule_state == "awaiting_stream" else "PROGRAMADA"
        detail_label = (
            "Esperando activación de la señal tras el inicio"
            if schedule_state == "awaiting_stream"
            else "Pendiente de inicio"
        )
        label = "{} · {} · {} — {} · {} · {}".format(
            state_label,
            match.get("kickoff_local") or broadcast.get("kickoff_local") or "Próximamente",
            match.get("home_team") or "Local",
            match.get("away_team") or "Visitante",
            channels,
            detail_label,
        )
        item = xbmcgui.ListItem(label=label)
        item.setInfo("video", {
            "title": "{} — {}".format(match.get("home_team") or "", match.get("away_team") or ""),
            "plot": "{}. La ausencia actual de una dirección de vídeo no la descarta. MatchFinder mantiene el anuncio durante una breve ventana de activación y vuelve a comprobar las fuentes. Canales anunciados: {}".format(detail_label, channels),
            "mediatype": "video",
        })
        xbmcplugin.addDirectoryItem(
            HANDLE,
            action_url("broadcast_info", match_id=broadcast.get("id")),
            item,
            isFolder=False,
        )

    xbmcplugin.endOfDirectory(HANDLE)



def show_spanish_broadcasts(team_only=False):
    """Show Spanish TV broadcasters for today's football fixtures; this is not a player."""
    config = load_config(ADDON)
    club = config.get("football_club") or "FC Barcelona"
    team_filter = club.replace("FC ", "").strip() if team_only else ""
    cache_path = os.path.join(
        os.path.dirname(config["channel_db_path"]),
        "spanish_broadcasts.json",
    )

    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Consultando emisiones de fútbol en España…")
    try:
        matches = fetch_spanish_broadcasts(
            cache_path=cache_path,
            timeout=config.get("timeout", 10),
            team_filter=team_filter,
        )
    except Exception as exc:
        log("No se pudo consultar la guía de emisiones: {}".format(exc), xbmc.LOGERROR)
        notify(
            "No se pudo consultar la guía de emisiones de España.",
            icon=xbmcgui.NOTIFICATION_WARNING,
        )
        xbmcplugin.endOfDirectory(HANDLE)
        return
    finally:
        progress.close()

    xbmcplugin.setContent(HANDLE, "videos")
    if not matches:
        notify("No hay partidos con canales españoles en la programación actual.")
        xbmcplugin.endOfDirectory(HANDLE)
        return

    for match in matches[:150]:
        channels = " · ".join(match.get("channels") or [])
        when = "EN DIRECTO" if match.get("state") == "live" else (match.get("kickoff_local") or "Hoy")
        label = "{} · {} — {} · {}".format(
            when,
            match.get("home_team") or "Local",
            match.get("away_team") or "Visitante",
            channels,
        )
        if match.get("stale"):
            label = "[DATOS ALMACENADOS] " + label

        item = xbmcgui.ListItem(label=label)
        item.setInfo("video", {
            "title": "{} - {}".format(
                match.get("home_team") or "",
                match.get("away_team") or "",
            ),
            "plot": "{}\\nCanales en España: {}\\nFuente: TVEvents.org\\n{}".format(
                match.get("league") or "Fútbol",
                channels,
                match.get("match_url") or "",
            ),
            "mediatype": "video",
        })
        xbmcplugin.addDirectoryItem(
            HANDLE,
            action_url("broadcast_info", match_id=match.get("id")),
            item,
            isFolder=False,
        )

    xbmcplugin.endOfDirectory(HANDLE)


def show_spanish_broadcast_info(match_id):
    """Explain the broadcaster listing without implying that it is a playable stream."""
    config = load_config(ADDON)
    cache_path = os.path.join(
        os.path.dirname(config["channel_db_path"]),
        "spanish_broadcasts.json",
    )
    try:
        matches = fetch_spanish_broadcasts(
            cache_path=cache_path,
            timeout=config.get("timeout", 10),
        )
        scheduled_cache = os.path.join(
            os.path.dirname(config["channel_db_path"]),
            "scheduled_broadcasts.json",
        )
        retained = retain_future_broadcasts(matches, cache_path=scheduled_cache)
        match = next((row for row in matches if row.get("id") == str(match_id)), None)
        if not match:
            match = next((row for row in retained if row.get("id") == str(match_id)), None)
    except Exception as exc:
        log("No se pudo recuperar el detalle de la emisión: {}".format(exc), xbmc.LOGERROR)
        notify("No se pudo recuperar el detalle de la emisión.", icon=xbmcgui.NOTIFICATION_WARNING)
        return

    if not match:
        notify("El partido ya no aparece en la programación actual.")
        return

    message = "{}\\n{} — {}\\n\\nCanales en España:\\n{}\\n\\nFuente: TVEvents.org\\n{}\\n\\nLa guía identifica canales y plataformas; no proporciona una URL de vídeo reproducible.".format(
        match.get("league") or "Fútbol",
        match.get("home_team") or "",
        match.get("away_team") or "",
        "\\n".join(match.get("channels") or []),
        match.get("match_url") or "",
    )
    xbmcgui.Dialog().ok("Emisiones de fútbol en España", message)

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


def show_m3u_location():
    config = load_config(ADDON)
    xbmcgui.Dialog().ok(
        "MatchFinder",
        "TV: {}\nRadio: {}".format(config["tv_m3u_path"], config["radio_m3u_path"]),
    )


def run():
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
        play_stream_candidate(params.get("url", ""), params.get("title", "Partido"), params.get("source", ""))
    elif action == "show_candidate_url":
        show_candidate_url(params.get("url", ""), params.get("title", "Fuente de vídeo"))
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
        show_match_schedule(team_only=params.get("team") == "1")
    elif action == "broadcasts":
        show_spanish_broadcasts(team_only=params.get("team") == "1")
    elif action == "broadcast_info":
        show_spanish_broadcast_info(params.get("match_id", ""))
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
