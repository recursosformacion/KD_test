# -*- coding: utf-8 -*-
"""Pure formatting for the scanner's final Kodi notification."""


def build_scan_summary(summary):
    """Return (message, level) without depending on Kodi's notification API."""
    summary = summary or {}
    groups = [
        ("TDT", summary.get("national") or []),
        ("RADIOS", summary.get("radios") or []),
        ("FUTBOL", summary.get("futbol") or []),
        ("OTRAS", summary.get("otras") or []),
    ]
    parts = [
        "{} en {}".format(len(rows), {"TDT": "TDT", "RADIOS": "RADIOS", "FUTBOL": "FÚTBOL", "OTRAS": "OTRAS"}[label])
        for label, rows in groups
        if rows
    ]
    if parts:
        removed_total = (
            len(summary.get("removed_dead") or [])
            + len(summary.get("removed_stale") or [])
        )
        extras = []
        if removed_total:
            extras.append("{} eliminados".format(removed_total))
        scanned_count = summary.get("sources_scanned", 0)
        links_count = summary.get("links_found", 0)
        if scanned_count:
            extras.append(
                "{} fuentes / {} enlaces examinados".format(
                    scanned_count, links_count
                )
            )
        rejections = summary.get("rejection_counts") or {}
        if rejections:
            extras.append(
                "{} enlaces descartados por ser páginas web/HTML, no emisiones".format(
                    sum(rejections.values())
                )
            )
        suffix = " ({})".format(", ".join(extras)) if extras else ""
        return "M3U lista: {}.{}".format(" + ".join(parts), suffix), "info"

    failures = summary.get("failures") or []
    if failures:
        return (
            "No se pudo leer {} canal(es); no se han marcado como inactivos.".format(
                len(failures)
            ),
            "warning",
        )
    return "No se ha encontrado ningún enlace HTTP/HLS accesible.", "info"
