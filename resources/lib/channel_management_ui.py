# -*- coding: utf-8 -*-
"""Small interactive dialogs for channel metadata and favourites."""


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
