# -*- coding: utf-8 -*-
"""Interactive dialogs for channel metadata and administration."""


def toggle_favorite(repo, identifier, notify, refresh):
    channel = repo.get_channel(identifier)
    if not channel:
        return
    updated = repo.set_favorite(identifier, not channel.get("is_favorite"))
    notify("Añadido a favoritos." if updated["is_favorite"] else "Quitado de favoritos.")
    refresh()


def change_category_dialog(
    repo, identifier, categories, category_labels, topics,
    select_dialog, notify, refresh,
):
    channel = repo.get_channel(identifier)
    if not channel:
        return

    chosen = select_dialog(
        "Categoría para {}".format(channel.get("display_name") or identifier),
        [category_labels[category] for category in categories],
    )
    if chosen < 0:
        return

    new_category = categories[chosen]
    new_topic = None
    if new_category == "OTRAS":
        topic_index = select_dialog("Temática", list(topics))
        if topic_index >= 0:
            new_topic = list(topics)[topic_index]

    repo.set_category(identifier, new_category, topic=new_topic, lock=True)
    notify("Categoría actualizada a {}.".format(category_labels[new_category]))
    refresh()


def manage_channel_dialog(
    channel, repo, dialog, category_labels, notify, notify_error,
    verify, change_category,
):
    """Run one channel's administration menu using injected Kodi dependencies."""
    from resources.lib.channel_admin_service import STATUS_LABELS, channel_management_options

    identifier = channel["identifier"]
    status = channel["status"]
    options = channel_management_options(channel)
    selected = dialog.select(
        "{} — {} ({})".format(
            channel.get("display_name") or identifier,
            STATUS_LABELS.get(status, "Desconocido"),
            category_labels.get(channel.get("category", "OTRAS"), "Otras"),
        ),
        options,
    )
    if selected < 0 or selected >= len(options) or options[selected] == "Volver":
        return

    selected_action = options[selected]
    try:
        if selected_action == "Verificar ahora":
            verify([identifier])
            return
        if selected_action in ("Añadir a favoritos", "Quitar de favoritos"):
            repo.set_favorite(identifier, not channel.get("is_favorite"))
        elif selected_action == "Cambiar categoría":
            change_category(identifier)
            return
        elif selected_action == "Activar / restaurar":
            repo.set_status(identifier, "active")
        elif selected_action == "Marcar como sospechoso":
            repo.set_status(identifier, "suspect")
        elif selected_action == "Archivar":
            repo.set_status(identifier, "archived")
        elif selected_action == "Eliminar del catálogo":
            if not dialog.yesno(
                "Eliminar canal", "¿Eliminar {} y su historial?".format(identifier)
            ):
                return
            repo.remove_channel(identifier)
        notify("Catálogo actualizado.")
    except Exception as exc:
        notify_error("No se pudo actualizar: {}".format(exc))


def pick_channel_for_management(title, channels, dialog, notify, manage_channel):
    """Show at most 150 channels and dispatch the selected row."""
    if not channels:
        notify("No hay canales en este grupo.")
        return
    from resources.lib.channel_admin_service import channel_management_label

    labels = [channel_management_label(channel) for channel in channels[:150]]
    chosen = dialog.select(title, labels)
    if 0 <= chosen < min(len(channels), 150):
        manage_channel(channels[chosen])


def manage_channels_menu(repo, dialog, notify, manage_channel, add_channel, discover):
    """Render the channel-group menu and dispatch the chosen management action."""
    from resources.lib.channel_admin_service import group_channels_for_management

    groups = group_channels_for_management(repo.list_channels())
    options = [
        "Canales de Fútbol / Telegram ({})".format(len(groups["football_telegram"])),
        "Canales de TDT ({})".format(len(groups["tdt"])),
        "Emisoras de Radio ({})".format(len(groups["radio"])),
        "Otras cadenas ({})".format(len(groups["other"])),
        "Añadir canal de Telegram directamente a activos",
        "Añadir candidato de Telegram a pendientes",
        "Buscar canales en Telegram por palabras clave",
    ]
    selected = dialog.select("Gestión de canales — ¿qué quieres gestionar?", options)
    routes = [
        ("Canales de Fútbol / Telegram", groups["football_telegram"]),
        ("Canales de TDT", groups["tdt"]),
        ("Emisoras de Radio", groups["radio"]),
        ("Otras cadenas", groups["other"]),
    ]
    if 0 <= selected < len(routes):
        title, channels = routes[selected]
        pick_channel_for_management(title, channels, dialog, notify, manage_channel)
    elif selected == 4:
        add_channel(False)
    elif selected == 5:
        add_channel(True)
    elif selected == 6:
        discover()
