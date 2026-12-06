# -*- coding: utf-8 -*-
"""Kodi navigation, catalogue export and channel browsing."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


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
