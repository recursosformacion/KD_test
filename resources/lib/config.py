# -*- coding: utf-8 -*-
import os

import xbmcvfs

M3U_FILENAME = "matchfinder.m3u"


def _translate(path):
    # xbmc.translatePath was removed in Kodi 20 (Nexus); use xbmcvfs instead.
    return xbmcvfs.translatePath(path)


def _profile_path(addon):
    path = _translate(addon.getAddonInfo("profile"))
    if not os.path.isdir(path):
        os.makedirs(path)
    return path


def _resolve_m3u_path(configured, profile):
    """The setting stores a folder; legacy values may point to a .m3u file."""
    if not configured:
        return os.path.join(profile, M3U_FILENAME)
    configured = _translate(configured)
    if configured.lower().endswith((".m3u", ".m3u8")):
        return configured
    return os.path.join(configured, M3U_FILENAME)


def _parse_bool(value, default=False):
    text = str(value or "").strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    return default


def _parse_csv(value):
    return [x.strip() for x in (value or "").replace("\n", ",").split(",") if x.strip()]


def load_config(addon):
    profile = _profile_path(addon)
    configured_path = _resolve_m3u_path(addon.getSetting("m3u_path").strip(), profile)
    channels = _parse_csv(addon.getSetting("channels"))
    search_keywords = _parse_csv(addon.getSetting("search_keywords"))
    try:
        timeout = int(addon.getSetting("timeout") or "10")
    except ValueError:
        timeout = 10
    timeout = max(3, min(timeout, 30))
    try:
        lookback_hours = int(addon.getSetting("lookback_hours") or "6")
    except ValueError:
        lookback_hours = 6
    lookback_hours = max(1, min(lookback_hours, 48))
    try:
        min_subscribers = int(addon.getSetting("min_subscribers") or "5000")
    except ValueError:
        min_subscribers = 5000
    min_subscribers = max(0, min_subscribers)
    try:
        api_id = int(addon.getSetting("api_id") or "0")
    except ValueError:
        api_id = 0
    return {
        "api_id": api_id,
        "api_hash": addon.getSetting("api_hash").strip(),
        "phone": addon.getSetting("phone").strip(),
        "session_path": os.path.join(profile, "telegram_session"),
        "channel_db_path": os.path.join(profile, "channels.sqlite"),
        "channels": channels,
        "search_keywords": search_keywords,
        "min_subscribers": min_subscribers,
        "auto_discover": _parse_bool(addon.getSetting("auto_discover"), True),
        "auto_scan_on_startup": _parse_bool(addon.getSetting("auto_scan_on_startup"), True),
        "include_national_tv": _parse_bool(addon.getSetting("include_national_tv"), True),
        "include_national_radios": _parse_bool(addon.getSetting("include_national_radios"), True),
        "lookback_hours": lookback_hours,
        "timeout": timeout,
        "m3u_path": configured_path,
    }
