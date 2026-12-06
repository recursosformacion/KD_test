# -*- coding: utf-8 -*-
"""Telegram channel discovery, invites, administration and scan actions."""

def configure(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith('__')})


def show_invites():
    config = load_config(ADDON)
    repo = ChannelRepository(config["channel_db_path"])
    invites = repo.list_invites(status="pending_user")
    if not invites:
        notify("No hay invitaciones privadas pendientes.")
        return
    labels = [
        "{} (desde {})".format(inv["url"], inv["source_channel"] or "Telegram")
        for inv in invites
    ]
    idx = xbmcgui.Dialog().select(
        "Invitaciones privadas — elige una para mostrar su QR",
        labels,
    )
    if idx < 0:
        return
    inv = invites[idx]
    qr_path = os.path.join(
        os.path.dirname(config["channel_db_path"]),
        "invite_qr_{}.png".format(inv["invite_hash"][:10]),
    )
    from resources.lib.qr_helper import generate_qr_png
    generated = generate_qr_png(inv["url"], qr_path)
    if generated:
        dialog = _QRInviteDialog(generated, inv["url"], inv.get("source_channel", ""))
        dialog.doModal()
        dismissed = dialog.mark_dismissed
        del dialog
        if dismissed:
            repo.dismiss_invite(inv["invite_hash"])
            notify("Invitación marcada como revisada.")
        return

    if xbmcgui.Dialog().yesno(
        "Invitación privada",
        "MatchFinder no entra automáticamente en grupos privados.\n"
        "Enlace: {}\n\n¿Marcar esta invitación como revisada?".format(inv["url"]),
    ):
        repo.dismiss_invite(inv["invite_hash"])
        notify("Invitación marcada como revisada.")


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
    labels = ["{} ({} palabras)".format(s["name"], len(s["keywords"])) for s in sets]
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

    from resources.lib.channel_discovery_service import deduplicate_keywords
    unique_keywords = deduplicate_keywords(keywords)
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

    from resources.lib.telegram_client import TelegramError, TelegramSource
    progress = xbmcgui.DialogProgress()
    progress.create("MatchFinder", "Buscando canales (mín. {} suscriptores)…".format(min_subscribers))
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

    from resources.lib.channel_discovery_service import build_discovery_result_labels
    existing_ids = {ch["identifier"] for ch in repo.list_channels()}
    result_labels = build_discovery_result_labels(results, existing_ids)
    selected_indices = xbmcgui.Dialog().multiselect(
        "Selecciona los canales a guardar/actualizar ({} encontrados)".format(len(results)),
        result_labels,
    )
    if not selected_indices:
        return

    from resources.lib.channel_discovery_service import save_selected_discovery_channels
    saved_count = save_selected_discovery_channels(repo, results, selected_indices)
    notify("{} canal(es) guardados o actualizados.".format(saved_count))


def manage_channel(channel):
    from resources.lib.channel_management_ui import manage_channel_dialog
    manage_channel_dialog(
        channel,
        repository(),
        xbmcgui.Dialog(),
        CATEGORY_LABELS,
        notify,
        lambda message: notify(message, icon=xbmcgui.NOTIFICATION_ERROR),
        scan,
        change_category_dialog,
    )


def manage_channels():
    try:
        from resources.lib.channel_management_ui import manage_channels_menu
        manage_channels_menu(
            repository(),
            xbmcgui.Dialog(),
            notify,
            manage_channel,
            add_channel,
            discover_channels_interactive,
        )
    except Exception as exc:
        log("Error al gestionar canales: {}".format(exc), xbmc.LOGERROR)
        notify("Error en el catálogo: {}".format(exc), icon=xbmcgui.NOTIFICATION_ERROR)



def scan(channels_override=None, refresh_tdt_radios=False):
    from resources.lib.scanner import run_scan
    from resources.lib.scan_controller import execute_scan_dialog

    config = load_config(ADDON)
    repo_factory = lambda: ChannelRepository(config["channel_db_path"])
    return execute_scan_dialog(
        config,
        repo_factory,
        run_scan,
        xbmcgui.DialogProgress,
        notify,
        ADDON.openSettings,
        gui=xbmcgui,
        warning_icon=xbmcgui.NOTIFICATION_WARNING,
        error_icon=xbmcgui.NOTIFICATION_ERROR,
        logger=log,
        error_level=xbmc.LOGERROR,
        channels_override=channels_override,
        refresh_tdt_radios=refresh_tdt_radios,
    )


def show_scheduled_info(home, away, when, channels, state, team_only=False, today_only=False):
    """Offer a real refresh instead of promising an automatic retry that never runs."""
    from resources.lib.match_schedule_ui import confirm_scheduled_refresh

    if confirm_scheduled_refresh(xbmcgui.Dialog(), home, away, when, state):
        show_match_schedule(team_only=team_only, today_only=today_only)


def show_m3u_location():
    config = load_config(ADDON)
    xbmcgui.Dialog().ok(
        "MatchFinder",
        "TV: {}\nRadio: {}".format(config["tv_m3u_path"], config["radio_m3u_path"]),
    )
