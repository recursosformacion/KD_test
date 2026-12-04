# -*- coding: utf-8 -*-
"""Kodi entry point for MatchFinder — worldwide TV, Radio, Football & Other catalogue."""
import json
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
from resources.lib.match_schedule import fetch_upcoming_matches, source_matches_event
from resources.lib.m3u_writer import write_m3u
from resources.lib.national_tv import fetch_spanish_national_channels, fetch_spanish_radio_channels
from resources.lib.qr_helper import generate_qr_png
from resources.lib.research.repository import ResearchRepository
from resources.lib.research.cases import CASES as RESEARCH_CASES
from resources.lib.research.findings import FINDINGS as RESEARCH_FINDINGS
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
    add_item("INVESTIGACIÓN LaLiga", action_url("research_menu"), is_folder=True)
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
    add_item("Buscar y comprobar fuentes deportivas", action_url("scan"), is_folder=False)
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



def play_stream_candidate(url, title="Partido"):
    """Resolve a verified football candidate; Kodi opens the player in fullscreen."""
    if not url or not url.lower().startswith(("http://", "https://")):
        notify("La fuente no tiene una dirección reproducible.", icon=xbmcgui.NOTIFICATION_WARNING)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    item = xbmcgui.ListItem(path=url)
    item.setLabel(title)
    item.setInfo("video", {"title": title, "mediatype": "video"})
    item.setProperty("IsPlayable", "true")
    xbmcplugin.setResolvedUrl(HANDLE, True, item)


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
    """Show only matches with a verified playable source; selecting one plays it."""
    config = load_config(ADDON)
    club = config.get("football_club") or "FC Barcelona"
    team_filter = club.replace("FC ", "").strip() if team_only else ""

    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Comprobando partidos con emisiones disponibles…")
    try:
        matches = fetch_upcoming_matches(team_filter=team_filter, timeout=10)
        candidates = repository().list_stream_candidates(
            category="FUTBOL", status="active", limit=2000
        )
        operational = [
            item for item in candidates
            if item.get("availability") in ("hls", "direct_stream")
            and item.get("url", "").lower().startswith(("http://", "https://"))
        ]
        grouped = []
        for match in matches:
            sources = [
                item for item in operational
                if source_matches_event(item, match)
            ]
            if sources:
                # A match is listed only when at least one source passed verification.
                # Prefer HLS, then stable alphabetical ordering for deterministic choice.
                sources.sort(key=lambda item: (
                    0 if item.get("availability") == "hls" else 1,
                    (item.get("title") or "").casefold(),
                    item.get("url") or "",
                ))
                grouped.append((match, sources[0]))
    finally:
        progress.close()

    xbmcplugin.setContent(HANDLE, "videos")
    if not grouped:
        notify("No hay partidos con una emisión reproducible disponible.")
        xbmcplugin.endOfDirectory(HANDLE)
        return

    for match, source in grouped[:100]:
        when = "EN DIRECTO" if match.get("state") == "in" else (match.get("kickoff_local") or "Próximo")
        match_label = "{} · {} — {}".format(
            when,
            match.get("league") or "Fútbol",
            match.get("name") or "Partido",
        )
        item = xbmcgui.ListItem(label=match_label)
        item.setInfo("video", {
            "title": match.get("name") or "Partido",
            "plot": "{} vs {}\n{}\n{}".format(
                match.get("home_team") or "",
                match.get("away_team") or "",
                match.get("kickoff_local") or "",
                match.get("status_detail") or "Programado",
            ),
            "mediatype": "video",
        })
        item.setProperty("IsPlayable", "true")
        xbmcplugin.addDirectoryItem(
            HANDLE,
            action_url(
                "play_candidate",
                url=source["url"],
                title=match.get("name") or source.get("title") or "Partido",
            ),
            item,
            isFolder=False,
        )

    xbmcplugin.endOfDirectory(HANDLE)



# --- Independent LaLiga research workspace (does not touch channel catalogue) ---

def research_repository():
    config = load_config(ADDON)
    database = os.path.join(os.path.dirname(config["channel_db_path"]), "research.sqlite")
    return ResearchRepository(database)


def research_menu():
    repo = research_repository()
    services = repo.list_services()
    observations = repo.list_observations(limit=1000)
    add_item("Casos documentados ({})".format(len(RESEARCH_CASES)), action_url("research_cases"), is_folder=True)
    add_item("Análisis: dónde falla la protección", action_url("research_findings"), is_folder=False)
    add_item("Partidos de LaLiga EA Sports", action_url("research_matches"), is_folder=True)
    add_item("Servicios identificados ({})".format(len(services)), action_url("research_services"), is_folder=True)
    add_item("Añadir hallazgo manual (opcional)", action_url("research_add_service"), is_folder=False)
    add_item("Observaciones y evidencias ({})".format(len(observations)), action_url("research_observations"), is_folder=True)
    add_item("Exportar expediente de investigación", action_url("research_export"), is_folder=False)
    xbmcplugin.endOfDirectory(HANDLE)




def research_findings():
    """Display the cross-case synthesis and its evidentiary limits."""
    sections = []
    for title, body, source in RESEARCH_FINDINGS:
        sections.append("{}\n{}\n{}".format(title, body, source))
    xbmcgui.Dialog().text(
        "Investigación LaLiga · Dónde falla la protección",
        "\n\n".join(sections),
    )



def research_cases():
    """Show curated public case files; these are documentary records, not access links."""
    cases = RESEARCH_CASES
    labels = [
        "{} · {} · {}".format(item["name"], item["date"], item["status"])
        for item in cases
    ]
    selected = xbmcgui.Dialog().select("Casos públicos documentados", labels)
    if selected < 0:
        return
    item = cases[selected]
    body = (
        "Fecha: {date}\nEstado: {status}\n\n"
        "HECHOS DOCUMENTADOS\n{summary}\n\n"
        "QUÉ REVELA SOBRE EL FALLO\n{failure}\n\n"
        "LÍMITES DE LA EVIDENCIA\n{evidence}\n\n"
        "FUENTE PÚBLICA\n{reference}"
    ).format(**item)
    xbmcgui.Dialog().text(item["name"], body)



def research_matches():
    """Browse LaLiga fixtures for evidence logging only; this view never plays streams."""
    progress = xbmcgui.DialogProgress()
    progress.create("Investigación LaLiga", "Consultando calendario de LaLiga EA Sports…")
    try:
        matches = fetch_upcoming_matches(leagues=[("esp.1", "LaLiga EA Sports")], timeout=10)
    finally:
        progress.close()
    if not matches:
        notify("No se ha podido obtener el calendario de LaLiga.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    labels = [
        "{} · {}".format(match.get("kickoff_local") or "Fecha pendiente", match.get("name") or "Encuentro")
        for match in matches[:100]
    ]
    selected = xbmcgui.Dialog().select("Selecciona el encuentro que vas a investigar", labels)
    if selected >= 0:
        research_record_observation(match=matches[selected])


def research_services():
    services = research_repository().list_services()
    if not services:
        notify("Todavía no hay servicios documentados.")
        return
    labels = [
        "{} · {} · {} · {} observ.".format(
            item["name"], item["domain"], item["state"], item["observations"]
        ) for item in services
    ]
    selected = xbmcgui.Dialog().select("Servicios documentados", labels)
    if selected >= 0:
        research_service_detail(services[selected]["id"])


def research_service_detail(service_id):
    repo = research_repository()
    service = repo.get_service(service_id)
    if not service:
        notify("El servicio ya no existe.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    observations = repo.list_observations(service_id=service_id, limit=100)
    lines = [
        "Dominio: {}".format(service["domain"]),
        "Estado: {} · autorización: {}".format(service["state"], service["authorisation"]),
        "Tipo: {}".format(service["service_type"]),
        "Primera observación: {}".format(service["first_seen"]),
        "Última observación: {}".format(service["last_seen"]),
        "Referencia pública: {}".format(service["public_reference"] or "No indicada"),
        "", "Observaciones: {}".format(len(observations)),
    ]
    for row in observations[:8]:
        lines.append("{} · {} · {} · {}".format(
            row["observed_at"], row["match_name"], row["country"], row["playback_state"]
        ))
    xbmcgui.Dialog().text(service["name"], "\n".join(lines))
    if xbmcgui.Dialog().yesno("Investigación LaLiga", "¿Registrar una nueva observación de este servicio?"):
        research_record_observation(service_id=service_id)


def research_add_service():
    repo = research_repository()
    name = (xbmcgui.Dialog().input("Nombre público del servicio") or "").strip()
    if not name:
        return
    domain = (xbmcgui.Dialog().input("Dominio o página pública del servicio") or "").strip()
    if not domain:
        return
    method_labels = ["Web", "Aplicación", "IPTV", "P2P", "Red social", "Otro"]
    method_values = ["web", "app", "iptv", "p2p", "social", "other"]
    method_idx = xbmcgui.Dialog().select("Tipo de servicio", method_labels)
    if method_idx < 0:
        return
    state_labels = ["No verificado", "Observado", "Histórico", "Bloqueado"]
    state_values = ["unverified", "observed", "historical", "blocked"]
    state_idx = xbmcgui.Dialog().select("Estado documental", state_labels)
    if state_idx < 0:
        return
    auth_labels = ["Desconocido", "Autorizado", "No autorizado (acreditado)", "Presuntamente no autorizado"]
    auth_values = ["unknown", "authorised", "unauthorised", "alleged"]
    auth_idx = xbmcgui.Dialog().select("Estado de autorización", auth_labels)
    if auth_idx < 0:
        return
    reference = (xbmcgui.Dialog().input("Referencia pública (opcional)") or "").strip()
    notes = (xbmcgui.Dialog().input("Notas (opcional)") or "").strip()
    try:
        saved = repo.add_service(
            name, domain, service_type=method_values[method_idx],
            state=state_values[state_idx], authorisation=auth_values[auth_idx],
            public_reference=reference, notes=notes,
        )
        notify("Servicio guardado: {}".format(saved["domain"]))
        xbmc.executebuiltin("Container.Refresh")
    except Exception as exc:
        log("Investigación LaLiga: {}".format(exc), xbmc.LOGERROR)
        notify("No se pudo guardar el servicio: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def research_record_observation(match=None, service_id=None):
    repo = research_repository()
    services = repo.list_services()
    if not services:
        notify("Primero registra un servicio en Investigación LaLiga.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    if service_id is None:
        labels = ["{} ({})".format(item["name"], item["domain"]) for item in services]
        chosen = xbmcgui.Dialog().select("Servicio observado", labels)
        if chosen < 0:
            return
        service_id = services[chosen]["id"]
    service = repo.get_service(service_id)
    if not service:
        return
    if match:
        match_name = match.get("name") or "Encuentro LaLiga"
        home, away = match.get("home_team") or "", match.get("away_team") or ""
        kickoff = match.get("kickoff_utc") or ""
    else:
        match_name = (xbmcgui.Dialog().input("Encuentro (equipos)") or "").strip()
        if not match_name:
            return
        home = (xbmcgui.Dialog().input("Equipo local (opcional)") or "").strip()
        away = (xbmcgui.Dialog().input("Equipo visitante (opcional)") or "").strip()
        kickoff = (xbmcgui.Dialog().input("Fecha/hora del partido (opcional)") or "").strip()
    country = (xbmcgui.Dialog().input("País desde el que se comprueba", defaultt="España") or "").strip()
    method_labels = ["Web", "Aplicación", "IPTV", "P2P", "Red social", "Otro"]
    method_values = ["web", "app", "iptv", "p2p", "social", "other"]
    method_idx = xbmcgui.Dialog().select("Vía de acceso observada", method_labels)
    if method_idx < 0:
        return
    registration = xbmcgui.Dialog().yesno("Acceso", "¿Requiere registro?")
    payment = xbmcgui.Dialog().yesno("Acceso", "¿Requiere pago o suscripción?")
    vpn = xbmcgui.Dialog().yesno("Territorio", "¿Se utilizó VPN?")
    playback_labels = [
        "Solo anunciado", "Aparece en catálogo", "Se abre el reproductor",
        "Reproducción parcial", "Partido completo comprobado", "Sin acceso", "No comprobado",
    ]
    playback_values = ["announced", "catalogued", "player_opened", "partial", "full", "no_access", "not_tested"]
    playback_idx = xbmcgui.Dialog().select("Resultado comprobado", playback_labels)
    if playback_idx < 0:
        return
    duration = 0
    if playback_values[playback_idx] in ("partial", "full"):
        raw = xbmcgui.Dialog().input("Minutos reproducidos (aproximados)", defaultt="90", type=xbmcgui.INPUT_NUMERIC)
        try:
            duration = max(0, int(raw or "0"))
        except ValueError:
            duration = 0
    auth_labels = ["Desconocido", "Autorizado", "No autorizado (acreditado)", "Presuntamente no autorizado"]
    auth_values = ["unknown", "authorised", "unauthorised", "alleged"]
    auth_idx = xbmcgui.Dialog().select("Autorización territorial y de derechos", auth_labels)
    if auth_idx < 0:
        return
    evidence = (xbmcgui.Dialog().input("Referencia pública de la evidencia (opcional)") or "").strip()
    notes = (xbmcgui.Dialog().input("Notas de la comprobación (opcional)") or "").strip()
    try:
        repo.record_observation(
            service_id, match_name, home, away, kickoff, country, method_values[method_idx],
            registration, payment, vpn, playback_values[playback_idx], duration,
            auth_values[auth_idx], evidence, notes,
        )
        notify("Observación registrada para {}".format(service["name"]))
        xbmc.executebuiltin("Container.Refresh")
    except Exception as exc:
        log("Investigación LaLiga: {}".format(exc), xbmc.LOGERROR)
        notify("No se pudo registrar la observación: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def research_export():
    """Export a portable evidence register without stream/player endpoints."""
    config = load_config(ADDON)
    repo = research_repository()
    payload = {
        "schema": "matchfinder-laliga-research/1.0",
        "exported_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "services": repo.list_services(),
        "observations": repo.list_observations(limit=1000),
        "notice": "Public service references and research records only; no playable stream URLs are stored.",
    }
    path = os.path.join(os.path.dirname(config["channel_db_path"]), "research-export.json")
    try:
        with open(path, "w", encoding="utf-8") as output:
            json.dump(payload, output, ensure_ascii=False, indent=2)
        xbmcgui.Dialog().ok("Investigación LaLiga", "Expediente exportado:\n{}".format(path))
    except Exception as exc:
        log("No se pudo exportar la investigación: {}".format(exc), xbmc.LOGERROR)
        notify("Error exportando el expediente: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def research_observations():
    rows = research_repository().list_observations(limit=200)
    if not rows:
        notify("No hay observaciones registradas.")
        return
    labels = [
        "{} · {} · {} · {} · {}".format(
            row["observed_at"][:16], row["service_name"], row["match_name"],
            row["country"] or "País desconocido", row["playback_state"],
        ) for row in rows
    ]
    selected = xbmcgui.Dialog().select("Registro de observaciones", labels)
    if selected < 0:
        return
    row = rows[selected]
    xbmcgui.Dialog().text(
        "Evidencia · {}".format(row["service_name"]),
        "Dominio: {}\nEncuentro: {}\nFecha partido: {}\nPaís: {}\n"
        "Método: {}\nRegistro: {} · Pago: {} · VPN: {}\n"
        "Resultado: {} · Duración: {} min\nAutorización: {}\n"
        "Referencia: {}\nHuella SHA-256: {}\nNotas: {}".format(
            row["service_domain"], row["match_name"], row["kickoff"], row["country"],
            row["access_method"], "Sí" if row["registration_required"] else "No",
            "Sí" if row["payment_required"] else "No", "Sí" if row["vpn_used"] else "No",
            row["playback_state"], row["duration_minutes"], row["authorisation"],
            row["evidence_reference"] or "No indicada", row["evidence_fingerprint"],
            row["notes"] or "—",
        ),
    )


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
        play_stream_candidate(params.get("url", ""), params.get("title", "Partido"))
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
    elif action == "research_menu":
        research_menu()
    elif action == "research_findings":
        research_findings()
    elif action == "research_cases":
        research_cases()
    elif action == "research_matches":
        research_matches()
    elif action == "research_services":
        research_services()
    elif action == "research_add_service":
        research_add_service()
    elif action == "research_observations":
        research_observations()
    elif action == "research_export":
        research_export()
    elif action == "export_catalogs":
        export_catalog_m3us(refresh=params.get("refresh") == "1")
    elif action == "admin":
        admin_menu()
    elif action == "scan":
        scan(refresh_tdt_radios=False)
    elif action == "schedule":
        show_match_schedule(team_only=params.get("team") == "1")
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
