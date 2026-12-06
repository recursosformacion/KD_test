# -*- coding: utf-8 -*-
"""Pure formatting for the scanner's final Kodi notification."""


def build_scan_summary(summary):
    """Describe TV/radio exports separately from Football catalogue state."""
    summary = summary or {}
    parts = []
    national = summary.get("national") or []
    radios = summary.get("radios") or []
    otras = summary.get("otras") or []
    if national:
        parts.append("{} {}".format(len(national), "canal TV" if len(national) == 1 else "canales TV"))
    if radios:
        parts.append("{} {}".format(len(radios), "emisora de radio" if len(radios) == 1 else "emisoras de radio"))
    if otras:
        parts.append("{} {}".format(len(otras), "canal adicional" if len(otras) == 1 else "canales adicionales"))

    football_rows = summary.get("futbol") or []
    football_count = int(summary.get("futbol_unplayable_count") or 0)
    checked_now = int(summary.get("futbol_checked_this_scan") or 0)
    if football_rows or football_count or checked_now:
        parts.append(
            "Fútbol: {} emisiones reproducibles guardadas en el catálogo".format(
                len(football_rows)
            )
        )
        if checked_now:
            parts.append(
                "{} enlaces de Fútbol comprobados en esta pasada".format(checked_now)
            )
        if football_count:
            parts.append(
                "{} candidatas de Fútbol no reproducibles".format(football_count)
            )

    if parts:
        removed_total = (
            len(summary.get("removed_dead") or [])
            + len(summary.get("removed_stale") or [])
        )
        extras = []
        if removed_total:
            extras.append("{} canales retirados".format(removed_total))
        scanned_count = int(summary.get("sources_scanned") or 0)
        links_count = int(summary.get("links_found") or 0)
        if scanned_count:
            extras.append(
                "Telegram: {} canales y {} enlaces examinados".format(
                    scanned_count, links_count
                )
            )
        rejections = summary.get("rejection_counts") or {}
        rejected = sum(int(value or 0) for value in rejections.values())
        if rejected:
            extras.append(
                "{} enlaces descartados por no ser emisiones reproducibles".format(
                    rejected
                )
            )
        suffix = " ({})".format("; ".join(extras)) if extras else ""
        return "{}.{}".format("; ".join(parts), suffix), "info"

    failures = summary.get("failures") or []
    if failures:
        return (
            "No se pudo leer {} canal(es); no se han marcado como inactivos.".format(
                len(failures)
            ),
            "warning",
        )
    return "No se ha encontrado ningún enlace HTTP/HLS accesible.", "info"
