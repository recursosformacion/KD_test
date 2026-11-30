# -*- coding: utf-8 -*-
"""Kodi entry point for MatchFinder."""
import os
import sys
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib.config import load_config
from resources.lib.telegram_client import TelegramSource, TelegramError
from resources.lib.link_extractor import extract_links
from resources.lib.quality_checker import check_stream
from resources.lib.m3u_writer import write_m3u
from resources.lib.utils import log

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])


def notify(message, heading="MatchFinder", icon=xbmcgui.NOTIFICATION_INFO):
    xbmcgui.Dialog().notification(heading, message, icon, 5000)


def add_item(label, url, folder=False, playable=False):
    item = xbmcgui.ListItem(label=label)
    if playable:
        item.setProperty("IsPlayable", "true")
    xbmcplugin.addDirectoryItem(HANDLE, url, item, isFolder=folder)


def main_menu():
    base = sys.argv[0]
    add_item("Buscar enlaces en Telegram ahora", base + "?action=scan")
    add_item("Abrir lista M3U generada", base + "?action=open")
    add_item("Configuración", base + "?action=settings")
    xbmcplugin.endOfDirectory(HANDLE)


def scan():
    config = load_config(ADDON)
    if not config["api_id"] or not config["api_hash"] or not config["phone"]:
        notify("Configura api_id, api_hash y teléfono en Ajustes.", icon=xbmcgui.NOTIFICATION_WARNING)
        ADDON.openSettings()
        return
    if not config["channels"]:
        notify("Añade al menos un canal o chat autorizado.", icon=xbmcgui.NOTIFICATION_WARNING)
        ADDON.openSettings()
        return

    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Conectando con Telegram…")
    client = None
    try:
        client = TelegramSource(config, xbmcgui)
        messages = client.read_recent_messages()
        if progress.iscanceled():
            return
        urls = extract_links(messages)
        if not urls:
            notify("No se encontraron enlaces HTTP/HTTPS en los mensajes recientes.")
            return

        accepted = []
        total = len(urls)
        for index, entry in enumerate(urls):
            if progress.iscanceled():
                break
            progress.update(int((index / max(total, 1)) * 100),
                            "Comprobando enlaces…", entry["url"][:100])
            result = check_stream(entry["url"], config["timeout"])
            if result["ok"]:
                accepted.append({
                    "url": result["url"],
                    "title": entry.get("title") or result.get("title") or "Fuente de vídeo",
                    "quality": result.get("quality", ""),
                    "source": entry.get("source", ""),
                })
        if accepted:
            write_m3u(config["m3u_path"], accepted)
            notify("{} enlaces válidos guardados.".format(len(accepted)))
            log("M3U creada en {}".format(config["m3u_path"]))
        else:
            notify("No se ha encontrado ningún enlace reproducible.")
    except TelegramError as exc:
        log("Telegram: {}".format(exc), xbmc.LOGERROR)
        notify(str(exc), icon=xbmcgui.NOTIFICATION_ERROR)
    except Exception as exc:
        log("Error durante la búsqueda: {}".format(exc), xbmc.LOGERROR)
        notify("Error: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)
    finally:
        if client:
            client.close()
        progress.close()


def open_m3u():
    path = load_config(ADDON)["m3u_path"]
    if not os.path.isfile(path):
        notify("Todavía no existe la lista M3U.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    xbmc.executebuiltin('ActivateWindow(Programs)')
    xbmcgui.Dialog().ok("MatchFinder", "Lista generada en:\n{}".format(path))


def run():
    params = {}
    if len(sys.argv) > 2 and sys.argv[2]:
        from urllib.parse import parse_qsl
        params = dict(parse_qsl(sys.argv[2].lstrip("?")))
    action = params.get("action")
    if action == "scan":
        scan()
    elif action == "open":
        open_m3u()
    elif action == "settings":
        ADDON.openSettings()
    else:
        main_menu()


if __name__ == "__main__":
    run()
