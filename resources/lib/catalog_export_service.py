# -*- coding: utf-8 -*-
"""Pure transformations for exporting the TV and radio catalogues."""


def build_catalog_entries(channels):
    """Split active channels with a stream URL into TV and radio M3U rows."""
    tv_entries = []
    radio_entries = []

    for channel in channels or []:
        if channel.get("status") != "active" or not channel.get("stream_url"):
            continue

        category = channel.get("category") or "OTRAS"
        entry = {
            "url": channel["stream_url"],
            "title": channel.get("display_name") or channel["identifier"],
            "tvg_id": channel.get("tvg_id", ""),
            "tvg_logo": channel.get("tvg_logo", ""),
            "group": (
                "TDT - {}".format(channel.get("region"))
                if category == "TDT" and channel.get("region")
                else category
            ),
            "is_radio": category == "RADIOS" or bool(channel.get("is_radio")),
        }

        if category == "RADIOS" or entry["is_radio"]:
            radio_entries.append(entry)
        elif category != "FUTBOL":
            tv_entries.append(entry)

    return tv_entries, radio_entries
