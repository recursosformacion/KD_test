# -*- coding: utf-8 -*-
"""Catalog ranking, ordering and independent M3U export for scan results."""
from resources.lib.m3u_writer import write_m3u
from resources.lib.national_tv import (
    fetch_spanish_national_channels,
    fetch_spanish_radio_channels,
)
from resources.lib.utils import log

def rank_entries(entries):
    """Sort accepted stream entries best-first and assign 1-based rank."""
    ranked = sorted(
        entries,
        key=lambda e: (
            -int(e.get("score") or 0),
            -int(e.get("bitrate_kbps") or 0),
            int(e.get("latency_ms") or 999999),
        ),
    )
    for index, entry in enumerate(ranked, start=1):
        entry["rank"] = index
    return ranked


DEFAULT_GROUP_ORDER = (
    "FUTBOL",
    "TDT - Nacional",
    "TDT - Cataluña",
)


def order_m3u_entries(entries, priority_groups=None):
    """Order M3U entries so priority groups appear first while keeping per-group order.

    Default order: FUTBOL -> TDT - Nacional -> TDT - Cataluña -> remaining TDT
    regions (alphabetical) -> other TV groups -> RADIOS.
    """
    priorities = [g.strip().casefold() for g in (priority_groups or DEFAULT_GROUP_ORDER) if str(g or "").strip()]
    prio_index = {name: idx for idx, name in enumerate(priorities)}

    def _sort_key(entry):
        group = (entry.get("group") or "").strip()
        low = group.casefold()
        if low in prio_index:
            return (0, prio_index[low], "")
        if entry.get("is_radio") or low == "radios":
            return (3, 0, low)
        if low.startswith("tdt"):
            return (1, 0, low)
        return (2, 0, low)

    return sorted(entries, key=_sort_key)


def _cached_catalog_m3u_entries(repo, category):
    """Build M3U entries from already-saved catalog channels in SQLite."""
    rows = repo.query_channels(category=category, playable_only=True, status="active", limit=500)
    entries = []
    for ch in rows:
        is_radio = bool(ch.get("is_radio")) or category == "RADIOS"
        region = (ch.get("region") or "").strip()
        if category == "TDT" and region:
            group = "TDT - {}".format(region)
        else:
            group = category
        entries.append({
            "url": ch["stream_url"],
            "title": ch.get("display_name") or ch["identifier"],
            "quality": "",
            "group": group,
            "tvg_id": ch.get("tvg_id", ""),
            "tvg_logo": ch.get("tvg_logo", ""),
            "is_radio": is_radio,
        })
    return entries


def _cached_catalog_m3u_entries(repo, category):
    """Build M3U entries from already-saved catalog channels in SQLite."""
    rows = repo.query_channels(category=category, playable_only=True, status="active", limit=500)
    entries = []
    for ch in rows:
        is_radio = bool(ch.get("is_radio")) or category == "RADIOS"
        region = (ch.get("region") or "").strip()
        if category == "TDT" and region:
            group = "TDT - {}".format(region)
        else:
            group = category
        entries.append({
            "url": ch["stream_url"],
            "title": ch.get("display_name") or ch["identifier"],
            "quality": "",
            "group": group,
            "tvg_id": ch.get("tvg_id", ""),
            "tvg_logo": ch.get("tvg_logo", ""),
            "is_radio": is_radio,
        })
    return entries


def _export_scan_results(
    config, repo, accepted_by_url, progress, refresh_tdt_radios, channels,
    messages, urls, failures, removed_dead, removed_stale, rejection_counts,
    discovered_search, discovered_backups, discovered_invites,
):
        accepted = rank_entries(list(accepted_by_url.values()))
        # Export ONLY verified playable media streams (HLS or direct video/audio) to M3U.
        # Web pages, betting/spam links, unavailable URLs and unverified links are excluded.
        all_futbol_candidates = repo.list_stream_candidates(category="FUTBOL", limit=2000)
        saved_futbol = [
            item for item in all_futbol_candidates
            if item.get("availability") in ("hls", "direct_stream")
        ]
        log("Fútbol: {} emisiones verificadas disponibles en el catálogo interno ({} no reproducibles); no se exportan a M3U.".format(
            len(saved_futbol),
            len(all_futbol_candidates) - len(saved_futbol)))
        futbol_entries = [{
            "url": item["url"],
            "title": item.get("title") or item["url"],
            "quality": "",
            "group": "FUTBOL",
            "is_radio": False,
        } for item in saved_futbol]
        # Preserve already-active legacy records from databases created before candidate separation.
        legacy_futbol = [
            {"url": ch["stream_url"], "title": ch.get("display_name") or ch["identifier"],
             "quality": "", "group": "FUTBOL", "is_radio": False}
            for ch in repo.query_channels(category="FUTBOL", status="active", playable_only=True, limit=500)
            if ch.get("stream_url")
        ]
        known_urls = {item["url"].lower() for item in futbol_entries}
        futbol_entries.extend(item for item in legacy_futbol if item["url"].lower() not in known_urls)
        other_telegram_entries = [e for e in accepted if e.get("group") != "FUTBOL"]
    
        national = []
        radios = []
        if config.get("include_national_tv", True):
            cached_tdt = _cached_catalog_m3u_entries(repo, "TDT")
            if refresh_tdt_radios or not cached_tdt:
                progress(92, "Verificando TDT nacionales y autonómicos…")
                national = fetch_spanish_national_channels(
                    timeout=config.get("timeout", 10),
                    include_regional=config.get("include_regional_tv", True),
                )
                for item in national:
                    repo.upsert_catalog_channel(item)
            else:
                national = cached_tdt
        if config.get("include_national_radios", True):
            cached_radios = _cached_catalog_m3u_entries(repo, "RADIOS")
            if refresh_tdt_radios or not cached_radios:
                progress(95, "Verificando radios…")
                radios = fetch_spanish_radio_channels(
                    timeout=config.get("timeout", 10),
                    include_regional=False,
                )
                for item in radios:
                    repo.upsert_catalog_channel(item)
            else:
                radios = cached_radios
    
        # Also include any saved worldwide catalog channels (e.g. OTRAS / other countries) with stream_url.
        saved_other = [
            {
                "url": ch["stream_url"],
                "title": ch["display_name"] or ch["identifier"],
                "quality": "",
                "group": ch["category"] or "OTRAS",
                "tvg_id": ch.get("tvg_id", ""),
                "tvg_logo": ch.get("tvg_logo", ""),
                "is_radio": bool(ch.get("is_radio")),
            }
            for ch in repo.query_channels(category="OTRAS", status="active", limit=200)
            if ch.get("stream_url")
        ]
    
        # TV and Radio are exported independently. Football is no longer an IPTV
        # Simple Client playlist: it will be browsed and played inside MatchFinder.
        tv_entries = [
            entry for entry in (other_telegram_entries + saved_other + national)
            if not entry.get("is_radio") and entry.get("group") != "RADIOS"
        ]
        radio_entries = [
            entry for entry in (radios + other_telegram_entries)
            if entry.get("is_radio") or entry.get("group") == "RADIOS"
        ]
        tv_entries = order_m3u_entries(tv_entries, priority_groups=config.get("group_order") or DEFAULT_GROUP_ORDER)
        radio_entries = order_m3u_entries(radio_entries, priority_groups=("RADIOS",))
    
        progress(98, "Guardando listas independientes de TV y Radio…")
        write_m3u(config.get("tv_m3u_path") or config["m3u_path"], tv_entries)
        write_m3u(config.get("radio_m3u_path") or config["m3u_path"] + ".radio.m3u", radio_entries)
        log("Listas creadas: {} ({} TV) y {} ({} Radio). Fútbol queda dentro de MatchFinder.".format(
            config.get("tv_m3u_path") or config["m3u_path"],
            len(tv_entries),
            config.get("radio_m3u_path") or config["m3u_path"] + ".radio.m3u",
            len(radio_entries),
        ))
    
        return {
            "canceled": False,
            "no_channels": not channels and not tv_entries and not radio_entries and not futbol_entries,
            "national": national,
            "radios": radios,
            "accepted": accepted,
            "futbol": futbol_entries,
            "messages_read": len(messages) if channels else 0,
            "sources_scanned": len(channels),
            "links_found": len(urls) if channels else 0,
            "links_verified": len(accepted_by_url),
            "otras": other_telegram_entries + saved_other,
            "failures": failures,
            "removed_dead": removed_dead,
            "removed_stale": removed_stale,
            "rejection_counts": rejection_counts,
            "discovered_search": discovered_search,
            "discovered_backups": discovered_backups,
            "discovered_invites": discovered_invites,
            "m3u_path": config.get("tv_m3u_path") or config["m3u_path"],
            "tv_m3u_path": config.get("tv_m3u_path") or config["m3u_path"],
            "radio_m3u_path": config.get("radio_m3u_path") or config["m3u_path"] + ".radio.m3u",
        }
