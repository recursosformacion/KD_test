# -*- coding: utf-8 -*-
"""Worldwide catalogue exploration, favourites and keyword management."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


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
