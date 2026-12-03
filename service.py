# -*- coding: utf-8 -*-
"""Kodi startup service for automatic catalogue update and M3U generation."""
import os
import sys

# Must be set before any module imports asyncio (see telegram_client.py).
sys.modules["_asyncio"] = None

import xbmc
import xbmcaddon
import xbmcgui

from resources.lib.config import load_config
from resources.lib.scanner import run_scan
from resources.lib.storage.channel_repository import ChannelRepository
from resources.lib.telegram_client import TelegramError
from resources.lib.utils import log

STARTUP_DELAY_SECONDS = 15


def run_startup_scan():
    monitor = xbmc.Monitor()
    if monitor.waitForAbort(STARTUP_DELAY_SECONDS):
        return

    addon = xbmcaddon.Addon()
    config = load_config(addon)
    if not config.get("auto_scan_on_startup"):
        return

    if not config["api_id"] or not config["api_hash"] or not config["phone"]:
        log("Arranque automático omitido: faltan credenciales de Telegram.")
        return

    session_file = config["session_path"] + ".session"
    if not os.path.isfile(session_file):
        log("Arranque automático omitido: inicia sesión una vez desde el addon.")
        return

    log("Iniciando actualización automática del catálogo al arrancar Kodi…")
    try:
        repo = ChannelRepository(config["channel_db_path"])
        summary = run_scan(
            config,
            repo,
            gui=None,
            interactive=False,
            is_canceled=monitor.abortRequested,
        )
        if summary.get("canceled") or summary.get("no_channels"):
            return
        national = summary.get("national") or []
        radios = summary.get("radios") or []
        futbol = summary.get("futbol") or []
        otras = summary.get("otras") or []
        if national or radios or futbol or otras:
            xbmcgui.Dialog().notification(
                "MatchFinder",
                "Listas separadas actualizadas: {} TDT + {} Radio. Fútbol: {} fuentes verificadas; {} otras.".format(
                    len(national), len(radios), len(futbol), len(otras)
                ),
                xbmcgui.NOTIFICATION_INFO,
                5000,
            )
    except TelegramError as exc:
        log("Error de Telegram en arranque automático: {}".format(exc), xbmc.LOGWARNING)
    except Exception as exc:
        log("Error en arranque automático: {}".format(exc), xbmc.LOGERROR)


if __name__ == "__main__":
    run_startup_scan()
