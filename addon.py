# -*- coding: utf-8 -*-
"""Kodi entry point for MatchFinder."""
import os
import sys

# Must be set before any module imports asyncio (see telegram_client.py).
sys.modules["_asyncio"] = None
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin

from resources.lib.config import load_config
from resources.lib.scanner import run_scan
from resources.lib.storage.channel_repository import ChannelRepository
from resources.lib.telegram_client import TelegramError, TelegramSource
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
    add_item("Buscar enlaces y generar ranking M3U", action_url("scan"))
    add_item("Descubrir canales nuevos en Telegram", action_url("discover"))
    add_item("Gestionar palabras clave de búsqueda", action_url("keywords"))
    add_item("Gestionar canales", action_url("channels"))
    add_item("Mostrar ubicación de la lista M3U", action_url("show"))
    add_item("Configuración de Telegram, búsqueda y salida", action_url("settings"))
    xbmcplugin.endOfDirectory(HANDLE)


def _prompt_channel(title):
    # INPUT_ALPHANUM accepts Telegram identifiers containing @, underscores and hyphens.
    value = xbmcgui.Dialog().input(title, type=xbmcgui.INPUT_ALPHANUM)
    return (value or "").strip()


def _create_custom_keyword_set(repo):
    """Prompt for a custom set name and collect keywords one by one."""
    name = (xbmcgui.Dialog().input(
        "Nombre del conjunto personalizado",
        type=xbmcgui.INPUT_ALPHANUM,
    ) or "").strip()
    if not name:
        return None

    words = []
    while True:
        prompt = "Palabra clave #{} para '{}' (vacío para terminar)".format(len(words) + 1, name)
        word = (xbmcgui.Dialog().input(prompt, type=xbmcgui.INPUT_ALPHANUM) or "").strip()
        if not word:
            break
        words.append(word)

    if not words:
        notify("No se introdujo ninguna palabra clave.", icon=xbmcgui.NOTIFICATION_WARNING)
        return None

    try:
        saved = repo.save_keyword_set(name, words, enabled=True)
        notify("Conjunto '{}' guardado ({} palabras).".format(saved["name"], len(saved["keywords"])))
        return saved
    except Exception as exc:
        notify("No se pudo guardar: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)
        return None


def manage_keyword_sets():
    try:
        repo = repository()
        sets = repo.list_keyword_sets()
        enabled_count = sum(1 for s in sets if s["enabled"])
        action = xbmcgui.Dialog().select(
            "Palabras clave — {}/{} conjuntos activos".format(enabled_count, len(sets)),
            [
                "Activar / desactivar conjuntos para búsqueda automática",
                "Crear conjunto personalizado (palabra a palabra)",
                "Ver o eliminar conjuntos personalizados",
            ],
        )
        if action == 0:
            labels = [
                "{} ({} palabras){}".format(
                    s["name"],
                    len(s["keywords"]),
                    "" if s["is_builtin"] else " [Personalizado]",
                )
                for s in sets
            ]
            preselect = [idx for idx, s in enumerate(sets) if s["enabled"]]
            chosen = xbmcgui.Dialog().multiselect(
                "Selecciona los conjuntos activos",
                labels,
                preselect=preselect,
            )
            if chosen is None:
                return
            chosen_set = set(chosen)
            for idx, kset in enumerate(sets):
                should_enable = idx in chosen_set
                if kset["enabled"] != should_enable:
                    repo.set_keyword_set_enabled(kset["name"], should_enable)
            notify("{} conjunto(s) activos guardados.".format(len(chosen_set)))
        elif action == 1:
            _create_custom_keyword_set(repo)
        elif action == 2:
            custom_sets = [s for s in sets if not s["is_builtin"]]
            if not custom_sets:
                notify("Todavía no tienes conjuntos personalizados.")
                return
            labels = [
                "{} — {}".format(s["name"], ", ".join(s["keywords"][:4]))
                for s in custom_sets
            ]
            idx = xbmcgui.Dialog().select("Conjuntos personalizados", labels)
            if idx < 0:
                return
            chosen_set = custom_sets[idx]
            sub = xbmcgui.Dialog().select(
                chosen_set["name"],
                [
                    "Ver palabras ({})".format(len(chosen_set["keywords"])),
                    "Añadir más palabras",
                    "Eliminar conjunto",
                ],
            )
            if sub == 0:
                xbmcgui.Dialog().ok(
                    chosen_set["name"],
                    "\n".join(chosen_set["keywords"]),
                )
            elif sub == 1:
                extra = []
                while True:
                    word = (xbmcgui.Dialog().input(
                        "Nueva palabra para '{}' (vacío para terminar)".format(chosen_set["name"]),
                        type=xbmcgui.INPUT_ALPHANUM,
                    ) or "").strip()
                    if not word:
                        break
                    extra.append(word)
                if extra:
                    repo.save_keyword_set(
                        chosen_set["name"],
                        chosen_set["keywords"] + extra,
                        enabled=chosen_set["enabled"],
                    )
                    notify("Conjunto '{}' actualizado.".format(chosen_set["name"]))
            elif sub == 2:
                if xbmcgui.Dialog().yesno(
                    "Eliminar conjunto",
                    "¿Eliminar el conjunto '{}'?".format(chosen_set["name"]),
                ):
                    repo.delete_keyword_set(chosen_set["name"])
                    notify("Conjunto eliminado.")
    except Exception as exc:
        log("Error al gestionar palabras clave: {}".format(exc), xbmc.LOGERROR)
        notify("Error en palabras clave: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def add_channel(candidate=False):
    identifier = _prompt_channel("Nombre público, @usuario o enlace t.me")
    if not identifier:
        return
    try:
        name = xbmcgui.Dialog().input("Nombre descriptivo (opcional)") or ""
        repo = repository()
        if candidate:
            repo.add_candidate(identifier, name, "manual")
            notify("Canal añadido/actualizado en pendientes.")
        else:
            repo.add_channel(identifier, name, "manual")
            notify("Canal añadido/actualizado en la lista activa.")
    except Exception as exc:
        notify("No se pudo añadir: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)


def discover_channels_interactive():
    config = load_config(ADDON)
    if not config["api_id"] or not config["api_hash"] or not config["phone"]:
        notify("Configura api_id, api_hash y teléfono en Ajustes.", icon=xbmcgui.NOTIFICATION_WARNING)
        ADDON.openSettings()
        return

    repo = ChannelRepository(config["channel_db_path"])
    sets = repo.list_keyword_sets()
    labels = [
        "{} ({} palabras)".format(s["name"], len(s["keywords"]))
        for s in sets
    ]
    custom_option_index = len(labels)
    labels.append("+ Personalizadas (crear conjunto palabra a palabra)")
    preselect = [idx for idx, s in enumerate(sets) if s["enabled"]]

    selected_sets = xbmcgui.Dialog().multiselect(
        "Elige los conjuntos de palabras clave",
        labels,
        preselect=preselect,
    )
    if not selected_sets:
        return

    keywords = []
    for idx in selected_sets:
        if idx == custom_option_index:
            created = _create_custom_keyword_set(repo)
            if created:
                keywords.extend(created["keywords"])
        else:
            keywords.extend(sets[idx]["keywords"])

    # Deduplicate preserving order
    unique_keywords = []
    seen = set()
    for word in keywords:
        key = word.casefold()
        if key not in seen:
            seen.add(key)
            unique_keywords.append(word)
    if not unique_keywords:
        return

    default_min = str(config.get("min_subscribers", 5000))
    raw_min = xbmcgui.Dialog().input(
        "Mínimo de suscriptores por canal",
        defaultt=default_min,
        type=xbmcgui.INPUT_NUMERIC,
    )
    if raw_min == "":
        return
    try:
        min_subscribers = max(0, int(raw_min))
    except ValueError:
        min_subscribers = config.get("min_subscribers", 5000)

    progress = xbmcgui.DialogProgress()
    progress.create(
        "MatchFinder",
        "Buscando canales (mín. {} suscriptores)…".format(min_subscribers),
    )
    client = None
    try:
        client = TelegramSource(config, gui=xbmcgui, interactive=True)
        results = client.search_channels(
            unique_keywords,
            limit_per_keyword=20,
            min_subscribers=min_subscribers,
        )
    except TelegramError as exc:
        log("Telegram: {}".format(exc), xbmc.LOGERROR)
        notify(str(exc), icon=xbmcgui.NOTIFICATION_ERROR)
        return
    except Exception as exc:
        log("Error buscando canales: {}".format(exc), xbmc.LOGERROR)
        notify("Error: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)
        return
    finally:
        if client:
            client.close()
        progress.close()

    if not results:
        notify("No se encontraron canales con al menos {} suscriptores.".format(min_subscribers))
        return

    existing_ids = {ch["identifier"] for ch in repo.list_channels()}
    result_labels = [
        "{} (@{}) — {} suscr.{}".format(
            item["display_name"],
            item["identifier"],
            item["subscribers"],
            " [ya guardado]" if item["identifier"] in existing_ids else "",
        )
        for item in results
    ]
    selected_indices = xbmcgui.Dialog().multiselect(
        "Selecciona los canales a guardar/actualizar ({} encontrados)".format(len(results)),
        result_labels,
    )
    if not selected_indices:
        return

    for idx in selected_indices:
        item = results[idx]
        repo.add_channel(
            item["identifier"],
            item["display_name"],
            "search",
            subscribers=item["subscribers"],
        )
    notify("{} canal(es) guardados o actualizados.".format(len(selected_indices)))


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
                "Buscar canales en Telegram por palabras clave",
                "Añadir canal directamente a activos",
                "Añadir candidato a pendientes",
                "Consultar todos los canales",
            ],
        )
        if selected == 0:
            discover_channels_interactive()
            return
        if selected == 1:
            add_channel(False)
            return
        if selected == 2:
            add_channel(True)
            return
        if selected != 3:
            return
        if not channels:
            notify("El catálogo está vacío.")
            return
        labels = []
        for channel in channels:
            label = channel["display_name"] or channel["identifier"]
            rate = channel["validity_rate"]
            subs = channel.get("subscribers") or 0
            subs_txt = " · {} suscr.".format(subs) if subs else ""
            suffix = " — {:.0f}% válidos".format(rate * 100) if rate is not None else ""
            labels.append("{} [{}]{}{}".format(label, STATUS_LABELS[channel["status"]], subs_txt, suffix))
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
    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Conectando con Telegram…")
    try:
        summary = run_scan(
            config,
            repo,
            gui=xbmcgui,
            interactive=True,
            channels_override=channels_override,
            on_progress=lambda pct, msg: progress.update(pct, msg),
            is_canceled=progress.iscanceled,
        )
        if summary.get("canceled"):
            return
        if summary.get("no_channels"):
            notify(
                "Sin canales ni palabras clave activas. Activa conjuntos en Palabras clave o añade canales.",
                icon=xbmcgui.NOTIFICATION_WARNING,
            )
            return

        national = summary.get("national") or []
        radios = summary.get("radios") or []
        accepted = summary["accepted"]
        failures = summary["failures"]
        if national or radios or accepted:
            parts = []
            if national:
                parts.append("{} TDT".format(len(national)))
            if radios:
                parts.append("{} RADIOS".format(len(radios)))
            if accepted:
                parts.append("{} FUTBOL".format(len(accepted)))
            extra = " ({} canal sin leer)".format(len(failures)) if failures else ""
            notify("M3U guardada: {}.{}".format(" + ".join(parts), extra))
        elif failures:
            notify(
                "No se pudo leer {} canal(es); no se han marcado como inactivos.".format(len(failures)),
                icon=xbmcgui.NOTIFICATION_WARNING,
            )
        else:
            notify("No se ha encontrado ningún enlace HTTP/HLS accesible.")
    except TelegramError as exc:
        log("Telegram: {}".format(exc), xbmc.LOGERROR)
        notify(str(exc), icon=xbmcgui.NOTIFICATION_ERROR)
    except Exception as exc:
        log("Error durante la búsqueda: {}".format(exc), xbmc.LOGERROR)
        notify("Error: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)
    finally:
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
    elif action == "discover":
        discover_channels_interactive()
    elif action == "keywords":
        manage_keyword_sets()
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
