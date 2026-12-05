# -*- coding: utf-8 -*-
"""Pure grouping and labels for channel administration screens."""

STATUS_LABELS = {
    "active": "Activo",
    "pending": "Pendiente",
    "suspect": "Sospechoso",
    "archived": "Archivado",
}


def group_channels_for_management(channels):
    """Partition channels into the four groups shown by the admin menu."""
    rows = list(channels or [])
    return {
        "football_telegram": [
            row for row in rows
            if row.get("category") == "FUTBOL"
            or row.get("source_type") in ("telegram", "manual")
        ],
        "tdt": [row for row in rows if row.get("category") == "TDT"],
        "radio": [row for row in rows if row.get("category") == "RADIOS"],
        "other": [
            row for row in rows
            if row.get("category") == "OTRAS"
            and row.get("source_type") not in ("telegram", "manual")
        ],
    }


def channel_management_label(channel):
    """Build the compact label used to select a channel for administration."""
    name = channel.get("display_name") or channel.get("identifier") or "Canal"
    status = STATUS_LABELS.get(channel.get("status"), "Desconocido")
    rate = channel.get("validity_rate")
    subscribers = channel.get("subscribers") or 0
    suffix = " — {:.0f}% válidos".format(rate * 100) if rate is not None else ""
    subs = " · {} suscr.".format(subscribers) if subscribers else ""
    return "{} [{}]{}{}".format(name, status, subs, suffix)


def channel_management_options(channel):
    """Return action labels in the exact order expected by the admin dialog."""
    options = []
    if channel.get("status") == "pending":
        options.append("Verificar ahora")
    options.extend([
        "Quitar de favoritos" if channel.get("is_favorite") else "Añadir a favoritos",
        "Cambiar categoría",
        "Activar / restaurar",
        "Marcar como sospechoso",
        "Archivar",
        "Eliminar del catálogo",
        "Volver",
    ])
    return options
