# -*- coding: utf-8 -*-
import os
import xbmc


def _profile_path(addon):
    path = addon.getAddonInfo("profile")
    path = xbmc.translatePath(path)
    if not os.path.isdir(path):
        os.makedirs(path)
    return path


def load_config(addon):
    profile = _profile_path(addon)
    configured_path = addon.getSetting("m3u_path").strip()
    if configured_path:
        configured_path = xbmc.translatePath(configured_path)
    else:
        configured_path = os.path.join(profile, "matchfinder.m3u")
    raw_channels = addon.getSetting("channels")
    channels = [x.strip() for x in raw_channels.replace("\n", ",").split(",") if x.strip()]
    try:
        timeout = int(addon.getSetting("timeout") or "10")
    except ValueError:
        timeout = 10
    timeout = max(3, min(timeout, 30))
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
        "lookback_hours": 2,
        "timeout": timeout,
        "m3u_path": configured_path,
    }
