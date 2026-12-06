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

def main_menu(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation.main_menu(*args, **kwargs)

def tv_menu(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation.tv_menu(*args, **kwargs)

def radio_menu(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation.radio_menu(*args, **kwargs)

def football_menu(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation.football_menu(*args, **kwargs)

def export_catalog_m3us(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation.export_catalog_m3us(*args, **kwargs)

def admin_menu(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation.admin_menu(*args, **kwargs)

def browse_category(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation.browse_category(*args, **kwargs)

def _render_channel_page(*args, **kwargs):
    from resources.lib import addon_navigation
    addon_navigation.configure(globals())
    return addon_navigation._render_channel_page(*args, **kwargs)

def play_channel(*args, **kwargs):
    from resources.lib import addon_playback
    addon_playback.configure(globals())
    return addon_playback.play_channel(*args, **kwargs)

def play_stream_candidate(*args, **kwargs):
    from resources.lib import addon_playback
    addon_playback.configure(globals())
    return addon_playback.play_stream_candidate(*args, **kwargs)

def _open_url_in_browser(*args, **kwargs):
    from resources.lib import addon_playback
    addon_playback.configure(globals())
    return addon_playback._open_url_in_browser(*args, **kwargs)

def open_external_candidate(*args, **kwargs):
    from resources.lib import addon_playback
    addon_playback.configure(globals())
    return addon_playback.open_external_candidate(*args, **kwargs)

def show_candidate_url(*args, **kwargs):
    from resources.lib import addon_playback
    addon_playback.configure(globals())
    return addon_playback.show_candidate_url(*args, **kwargs)

def toggle_favorite(*args, **kwargs):
    from resources.lib import addon_catalog_ui
    addon_catalog_ui.configure(globals())
    return addon_catalog_ui.toggle_favorite(*args, **kwargs)

def change_category_dialog(*args, **kwargs):
    from resources.lib import addon_catalog_ui
    addon_catalog_ui.configure(globals())
    return addon_catalog_ui.change_category_dialog(*args, **kwargs)

def _select_country(*args, **kwargs):
    from resources.lib import addon_catalog_ui
    addon_catalog_ui.configure(globals())
    return addon_catalog_ui._select_country(*args, **kwargs)

def explore_worldwide(*args, **kwargs):
    from resources.lib import addon_catalog_ui
    addon_catalog_ui.configure(globals())
    return addon_catalog_ui.explore_worldwide(*args, **kwargs)

def _prompt_channel(*args, **kwargs):
    from resources.lib import addon_catalog_ui
    addon_catalog_ui.configure(globals())
    return addon_catalog_ui._prompt_channel(*args, **kwargs)

def _create_custom_keyword_set(*args, **kwargs):
    from resources.lib import addon_catalog_ui
    addon_catalog_ui.configure(globals())
    return addon_catalog_ui._create_custom_keyword_set(*args, **kwargs)

def manage_keyword_sets(*args, **kwargs):
    from resources.lib import addon_catalog_ui
    addon_catalog_ui.configure(globals())
    return addon_catalog_ui.manage_keyword_sets(*args, **kwargs)

def show_invites(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.show_invites(*args, **kwargs)

def add_channel(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.add_channel(*args, **kwargs)

def discover_channels_interactive(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.discover_channels_interactive(*args, **kwargs)

def manage_channel(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.manage_channel(*args, **kwargs)

def manage_channels(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.manage_channels(*args, **kwargs)

def scan(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.scan(*args, **kwargs)

def show_scheduled_info(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.show_scheduled_info(*args, **kwargs)

def show_m3u_location(*args, **kwargs):
    from resources.lib import addon_channel_admin
    addon_channel_admin.configure(globals())
    return addon_channel_admin.show_m3u_location(*args, **kwargs)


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



0def run():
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
