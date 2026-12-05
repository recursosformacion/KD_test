# -*- coding: utf-8 -*-
"""Rendering of paginated channel catalogue results."""


def render_channel_page(
    repo, category="", country="", region="", topic="", favorites_only=False,
    page=0, page_size=30, add_item=None, action_url=None,
    end_directory=None, channel_label=None,
):
    offset = page * page_size
    rows = repo.query_channels(
        category=category or None,
        country=country or None,
        region=region or None,
        topic=topic or None,
        favorites_only=favorites_only,
        playable_only=not favorites_only,
        limit=page_size + 1,
        offset=offset,
    )
    has_next = len(rows) > page_size
    page_rows = rows[:page_size]

    if not page_rows and page == 0 and category == "FUTBOL":
        add_item("No hay partidos verificados ahora — Actualizar ahora", action_url("scan"), is_folder=False)
        end_directory()
        return

    if page > 0:
        add_item(
            "← Página anterior",
            action_url(
                "favorites" if favorites_only else "browse",
                category=category,
                country=country,
                region=region,
                topic=topic,
                page=page - 1,
            ),
            is_folder=True,
        )

    for channel in page_rows:
        context_items = [
            (
                "Quitar de favoritos" if channel.get("is_favorite") else "Añadir a favoritos",
                "RunPlugin({})".format(action_url("toggle_fav", identifier=channel["identifier"])),
            ),
            (
                "Cambiar categoría",
                "RunPlugin({})".format(action_url("change_cat", identifier=channel["identifier"])),
            ),
        ]
        if channel.get("stream_url"):
            add_item(
                channel_label(channel),
                action_url("play", identifier=channel["identifier"]),
                is_folder=False,
                thumb=channel.get("tvg_logo", ""),
                is_playable=True,
                context_items=context_items,
            )
        else:
            add_item(
                channel_label(channel),
                action_url("channel_menu", identifier=channel["identifier"]),
                is_folder=False,
                thumb=channel.get("tvg_logo", ""),
                context_items=context_items,
            )

    if has_next:
        add_item(
            "Página siguiente →",
            action_url(
                "favorites" if favorites_only else "browse",
                category=category,
                country=country,
                region=region,
                topic=topic,
                page=page + 1,
            ),
            is_folder=True,
        )
    end_directory()
