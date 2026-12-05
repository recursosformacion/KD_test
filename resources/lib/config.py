# -*- coding: utf-8 -*-
import os
import re

import xbmcvfs

TV_M3U_FILENAME = "tv.m3u"
RADIO_M3U_FILENAME = "radio.m3u"
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")


def _translate(path):
    # xbmc.translatePath was removed in Kodi 20 (Nexus); use xbmcvfs instead.
    return xbmcvfs.translatePath(path)


def _profile_path(addon):
    path = _translate(addon.getAddonInfo("profile"))
    if not os.path.isdir(path):
        os.makedirs(path, exist_ok=True)
    return path


def _resolve_m3u_directory(configured, profile, platform_os=None):
    """Resolve the shared output directory, falling back to profile on cross-OS paths."""
    if not configured:
        return profile
    current_os = platform_os if platform_os is not None else os.name
    # Ignore Windows drive-letter paths (e.g. D:\...) when running on Android/Linux.
    if current_os != "nt" and _WINDOWS_DRIVE_RE.match(configured):
        return profile
    configured = _translate(configured)
    if current_os != "nt" and _WINDOWS_DRIVE_RE.match(configured):
        return profile
    if configured.lower().endswith((".m3u", ".m3u8")):
        return os.path.dirname(configured) or profile
    return configured


def _parse_bool(value, default=False):
    text = str(value or "").strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    return default


def _parse_int(value, default, minimum=None, maximum=None):
    try:
        parsed = int(value) if str(value or "").strip() != "" else default
    except ValueError:
        parsed = default
    if minimum is not None:
        parsed = max(minimum, parsed)
    if maximum is not None:
        parsed = min(maximum, parsed)
    return parsed


def _parse_csv(value):
    return [x.strip() for x in (value or "").replace("\n", ",").split(",") if x.strip()]


def load_config(addon):
    profile = _profile_path(addon)
    output_directory = _resolve_m3u_directory(addon.getSetting("m3u_path").strip(), profile)
    tv_m3u_path = os.path.join(output_directory, TV_M3U_FILENAME)
    radio_m3u_path = os.path.join(output_directory, RADIO_M3U_FILENAME)
    return {
        "api_id": _parse_int(addon.getSetting("api_id"), 0, minimum=0),
        "api_hash": addon.getSetting("api_hash").strip(),
        "phone": addon.getSetting("phone").strip(),
        "session_path": os.path.join(profile, "telegram_session"),
        "channel_db_path": os.path.join(profile, "channels.sqlite"),
        "channels": _parse_csv(addon.getSetting("channels")),
        "search_keywords": _parse_csv(addon.getSetting("search_keywords")),
        "min_subscribers": _parse_int(addon.getSetting("min_subscribers"), 0, minimum=0),
        "max_channels_per_scan": _parse_int(addon.getSetting("max_channels_per_scan"), 50, minimum=5, maximum=100),
        "max_discovery_depth": _parse_int(addon.getSetting("max_discovery_depth"), 1, minimum=0, maximum=3),
        "max_messages_per_channel": _parse_int(addon.getSetting("max_messages_per_channel"), 300, minimum=20, maximum=500),
        "auto_discover": _parse_bool(addon.getSetting("auto_discover"), True),
        "auto_scan_on_startup": _parse_bool(addon.getSetting("auto_scan_on_startup"), True),
        "include_national_tv": _parse_bool(addon.getSetting("include_national_tv"), True),
        "include_regional_tv": _parse_bool(addon.getSetting("include_regional_tv"), True),
        "include_national_radios": _parse_bool(addon.getSetting("include_national_radios"), True),
        "group_order": _parse_csv(addon.getSetting("group_order") or "FUTBOL, TDT - Nacional, TDT - Cataluña"),
        "lookback_hours": _parse_int(addon.getSetting("lookback_hours"), 24, minimum=1, maximum=48),
        "timeout": _parse_int(addon.getSetting("timeout"), 10, minimum=3, maximum=30),
        "football_club": (addon.getSetting("football_club") or "FC Barcelona").strip() or "FC Barcelona",
        "third_party_events_url": (addon.getSetting("third_party_events_url").strip() or "https://raw.githubusercontent.com/Zer0Spce/ZeroStreams/main/playlist.m3u"),
        "easyproxy_url": (addon.getSetting("easyproxy_url") or "").strip().rstrip("/"),
        "easyproxy_api_password": addon.getSetting("easyproxy_api_password").strip(),
        "m3u_path": tv_m3u_path,  # legacy key: now points to the TV playlist
        "m3u_directory": output_directory,
        "tv_m3u_path": tv_m3u_path,
        "radio_m3u_path": radio_m3u_path,
    }
