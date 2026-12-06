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

from resources.lib import (
    addon_navigation as _addon_navigation,
    addon_playback as _addon_playback,
    addon_catalog_ui as _addon_catalog_ui,
    addon_channel_admin as _addon_channel_admin,
    match_schedule_controller as _match_schedule_controller,
)


def _delegate(module, function_name):
    target = getattr(module, function_name)

    def invoke(*args, **kwargs):
        shared = {
            key: value
            for key, value in globals().items()
            if getattr(value, "_delegate_module", None) is not module
        }
        module.configure(shared)
        return target(*args, **kwargs)

    invoke.__name__ = function_name
    invoke._delegate_module = module
    return invoke


main_menu = _delegate(_addon_navigation, "main_menu")
tv_menu = _delegate(_addon_navigation, "tv_menu")
radio_menu = _delegate(_addon_navigation, "radio_menu")
football_menu = _delegate(_addon_navigation, "football_menu")
export_catalog_m3us = _delegate(_addon_navigation, "export_catalog_m3us")
admin_menu = _delegate(_addon_navigation, "admin_menu")
browse_category = _delegate(_addon_navigation, "browse_category")
_render_channel_page = _delegate(_addon_navigation, "_render_channel_page")

play_channel = _delegate(_addon_playback, "play_channel")
play_stream_candidate = _delegate(_addon_playback, "play_stream_candidate")
_open_url_in_browser = _delegate(_addon_playback, "_open_url_in_browser")
open_external_candidate = _delegate(_addon_playback, "open_external_candidate")
show_candidate_url = _delegate(_addon_playback, "show_candidate_url")
show_stream_quality = _delegate(_addon_playback, "show_stream_quality")

toggle_favorite = _delegate(_addon_catalog_ui, "toggle_favorite")
change_category_dialog = _delegate(_addon_catalog_ui, "change_category_dialog")
_select_country = _delegate(_addon_catalog_ui, "_select_country")
explore_worldwide = _delegate(_addon_catalog_ui, "explore_worldwide")
_prompt_channel = _delegate(_addon_catalog_ui, "_prompt_channel")
_create_custom_keyword_set = _delegate(_addon_catalog_ui, "_create_custom_keyword_set")
manage_keyword_sets = _delegate(_addon_catalog_ui, "manage_keyword_sets")

show_invites = _delegate(_addon_channel_admin, "show_invites")
add_channel = _delegate(_addon_channel_admin, "add_channel")
discover_channels_interactive = _delegate(_addon_channel_admin, "discover_channels_interactive")
manage_channel = _delegate(_addon_channel_admin, "manage_channel")
manage_channels = _delegate(_addon_channel_admin, "manage_channels")
scan = _delegate(_addon_channel_admin, "scan")
show_scheduled_info = _delegate(_addon_channel_admin, "show_scheduled_info")
show_m3u_location = _delegate(_addon_channel_admin, "show_m3u_location")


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


show_match_schedule = _delegate(_match_schedule_controller, "show_match_schedule")
show_source_diagnostics = _delegate(_match_schedule_controller, "show_source_diagnostics")
show_daddylive_events = _delegate(_match_schedule_controller, "show_daddylive_events")
def run():
    global ADDON, HANDLE
    ADDON = xbmcaddon.Addon()
    HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
    params = {}
    if len(sys.argv) > 2 and sys.argv[2]:
        params = dict(parse_qsl(sys.argv[2].lstrip("?")))
    from resources.lib.addon_dispatch import configure, dispatch
    configure(globals())
    return dispatch(params)



if __name__ == "__main__":
    run()
