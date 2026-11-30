# -*- coding: utf-8 -*-
"""Kodi entry point for MatchFinder."""
import os
import sys
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib.config import load_config
from resources.lib.telegram_client import TelegramSource, TelegramError
from resources.lib.link_extractor import extract_links
from resources.lib.quality_checker import check_stream
from resources.lib.m3u_writer import write_m3u
from resources.lib.storage.channel_repository import ChannelRepository
from resources.lib.utils import log

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])

STATUS_LABELS = {
    "active": "Activo",
    "pending": "Pendiente",
    "suspect": "Sospechoso",
    "archived": "Archivado",
}


def notify(message, heading="MatchFinder", icon=xbmcgui.NOTIFICATION_INFO):
    xbmcgui.Dialog().notification(heading, message, icon, 5000)


def add_item(label, url):
    item = xbmcgui.ListItem(label=label)
    xbmcplugin.addDirectoryItem(HANDLE, url, item, isFolder=False)


def action_url(action):
    return sys.argv[0] + "?" + urlencode({"action": action})


def repository():
    config = load_config(ADDON)
    return ChannelRepository(config["channel_db_path"])


def main_menu():
    add_item("Buscar enlaces de los canales activos", action_url("scan"))
    add_item("Gestionar canales", action_url("channels"))
    add_item("Mostrar ubicación de la lista M3U", action_url("show"))
    add_item("Configuración de Telegram y salida", action_url("settings"))
    xbmcplugin.endOfDirectory(HANDLE)


def _prompt_channel(title):
    # INPUT accepts Telegram identifiers containing @, underscores and hyphens.
    value = xbmcgui.Dialog().input(title, type=xbmcgui.INPUT_ALPHANUM)
    return (value or "").strip()


def add_channel(candidate=False):
    identifier = _prompt_channel("Nombre público, @usuario o enlace t.me")
    if not identifier:
        return
    try:
        name = xbmcgui.Dialog().input("Nombre descriptivo (opcional)") or ""
        repo = repository()
        if candidate:
            repo.add_candidate(identifier, name, "manual")
            notify("Canal añadido a pendientes de verificación.")
        else:
            repo.add_channel(identifier, name, "manual")
            notify("Canal añadido a la lista activa.")
    except Exception as exc:
        notify("No se pudo añadir: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def manage_channel(channel):
    repo = repository()
    identifier = channel["identifier"]
    status = channel["status"]
    options = []
    if status == "pending":
        options.append("Verificar ahora")
    options.extend([
        "Activar / restaurar",
        "Marcar como sospechoso",
        "Archivar",
        "Eliminar del catálogo",
        "Volver",
    ])
    selected = xbmcgui.Dialog().select(
        "{} — {}".format(channel["display_name"] or identifier, STATUS_LABELS[status]),
        options,
    )
    if selected < 0 or options[selected] == "Volver":
        return
    selected_action = options[selected]
    try:
        if selected_action == "Verificar ahora":
            scan([identifier])
            return
        if selected_action == "Activar / restaurar":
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


def manage_channels():
    try:
        repo = repository()
        channels = repo.list_channels()
        selected = xbmcgui.Dialog().select(
            "Gestionar canales — {} registrados".format(len(channels)),
            [
                "Añadir canal directamente a activos",
                "Añadir candidato a pendientes",
                "Consultar todos los canales",
            ],
        )
        if selected == 0:
            add_channel(False)
            return
        if selected == 1:
            add_channel(True)
            return
        if selected != 2:
            return
        if not channels:
            notify("El catálogo está vacío.")
            return
        labels = []
        for channel in channels:
            label = channel["display_name"] or channel["identifier"]
            rate = channel["validity_rate"]
            suffix = " — {:.0f}% válidos".format(rate * 100) if rate is not None else ""
            labels.append("{} [{}]{}".format(label, STATUS_LABELS[channel["status"]], suffix))
        chosen = xbmcgui.Dialog().select("Canales registrados", labels)
        if chosen >= 0:
            manage_channel(channels[chosen])
    except Exception as exc:
        log("Error al gestionar canales: {}".format(exc), xbmc.LOGERROR)
        notify("Error en el catálogo: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def scan(channels_override=None):
    config = load_config(ADDON)
    if not config["api_id"] or not config["api_hash"] or not config["phone"]:
        notify("Configura api_id, api_hash y teléfono en Ajustes.", icon=xbmcgui.NOTIFICATION_WARNING)
        ADDON.openSettings()
        return

    repo = ChannelRepository(config["channel_db_path"])
    channels = (
        list(channels_override)
        if channels_override
        else [item["identifier"] for item in repo.list_channels("active")]
        + [item["identifier"] for item in repo.list_channels("suspect")]
    )
    if not channels:
        notify("No hay canales activos. Entra en Gestionar canales para añadirlos.",
               icon=xbmcgui.NOTIFICATION_WARNING)
        return
    config["channels"] = channels

    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Conectando con Telegram…")
    client = None
    try:
        client = TelegramSource(config, xbmcgui)
        messages = client.read_recent_messages()
        if progress.iscanceled():
            return

        failures = list(client.failures)
        failed_channels = {item["channel"] for item in failures}
        for failure in failures:
            log("No se pudo leer el canal {}: {}".format(
                failure["channel"], failure["error"]), xbmc.LOGWARNING)

        urls = extract_links(messages)
        totals = {channel: 0 for channel in channels}
        valid = {channel: 0 for channel in channels}
        accepted = []
        accepted_urls = set()
        total = len(urls)

        for index, entry in enumerate(urls):
            if progress.iscanceled():
                break
            source = entry.get("source", "")
            if source in totals:
                totals[source] += 1
            progress.update(
                int((index / max(total, 1)) * 100),
                "Comprobando enlaces…",
                entry["url"][:100],
            )
            result = check_stream(entry["url"], config["timeout"])
            if result["ok"]:
                if source in valid:
                    valid[source] += 1
                dedupe_key = result["url"].lower()
                if dedupe_key in accepted_urls:
                    continue
                accepted_urls.add(dedupe_key)
                accepted.append({
                    "url": result["url"],
                    "title": entry.get("title") or result.get("title") or "Fuente de vídeo",
                    "quality": result.get("quality", ""),
                    "source": source,
                })

        # A failed Telegram read is not evidence that the channel is inactive.
        for channel in channels:
            if channel not in failed_channels:
                repo.record_evaluation(channel, totals[channel], valid[channel])

        transitions = repo.apply_lifecycle(exclude_identifiers=failed_channels)
        if transitions:
            log("Cambios de estado por inactividad: {}".format(transitions))

        if accepted:
            write_m3u(config["m3u_path"], accepted)
            notify("{} enlaces accesibles guardados.{}"
                   .format(len(accepted),
                           " {} canales no se pudieron leer.".format(len(failures)) if failures else ""))
            log("M3U creada en {}".format(config["m3u_path"]))
        elif failures:
            notify("No se pudo leer {} canal(es); no se han marcado como inactivos."
                   .format(len(failures)), icon=xbmcgui.NOTIFICATION_WARNING)
        else:
            notify("No se ha encontrado ningún enlace HTTP/HLS accesible.")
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


def show_m3u_location():
    path = load_config(ADDON)["m3u_path"]
    if not os.path.isfile(path):
        notify("Todavía no existe la lista M3U.", icon=xbmcgui.NOTIFICATION_WARNING)
        return
    xbmcgui.Dialog().ok("MatchFinder", "Lista M3U generada en:\n{}".format(path))


def run():
    params = {}
    if len(sys.argv) > 2 and sys.argv[2]:
        params = dict(parse_qsl(sys.argv[2].lstrip("?")))
    action = params.get("action")
    if action == "scan":
        scan()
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
