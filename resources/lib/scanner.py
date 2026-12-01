# -*- coding: utf-8 -*-
"""Shared discovery, stream verification, quality ranking and M3U generation."""
from resources.lib.link_extractor import extract_channel_references, extract_links
from resources.lib.m3u_writer import write_m3u
from resources.lib.national_tv import (
    fetch_spanish_national_channels,
    fetch_spanish_radio_channels,
)
from resources.lib.quality_checker import check_stream, compute_quality_score
from resources.lib.storage.channel_repository import normalize_channel
from resources.lib.telegram_client import TelegramSource
from resources.lib.utils import log

MAX_AUTO_CANDIDATES_PER_SCAN = 15


def _register_new_candidates(repo, items, source_label):
    """Upsert discovered channels (updates existing metadata, never duplicates).

    Returns identifiers of channels that were newly added to the catalogue.
    """
    existing = {ch["identifier"] for ch in repo.list_channels()}
    added = []
    for item in items:
        if isinstance(item, dict):
            raw_id = item.get("identifier", "")
            display_name = item.get("display_name", "")
            subscribers = int(item.get("subscribers", 0) or 0)
        else:
            raw_id = str(item)
            display_name = ""
            subscribers = 0
        try:
            norm = normalize_channel(raw_id)
        except ValueError:
            continue
        is_new = norm not in existing
        # Always upsert so existing channels refresh their name/subscribers without duplicating.
        repo.add_candidate(norm, display_name, source_label, subscribers=subscribers)
        if is_new:
            existing.add(norm)
            added.append(norm)
    return added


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


def run_scan(
    config,
    repo,
    gui=None,
    interactive=True,
    channels_override=None,
    on_progress=None,
    is_canceled=None,
):
    """Discover channels, read recent messages, rank working streams and write M3U."""
    progress = on_progress or (lambda pct, msg: None)
    canceled = is_canceled or (lambda: False)

    client = TelegramSource(config, gui=gui, interactive=interactive)
    discovered_search = []
    discovered_backups = []
    try:
        search_keywords = repo.active_keywords(config.get("search_keywords"))
        if channels_override is None and config.get("auto_discover") and search_keywords:
            min_subs = config.get("min_subscribers", 5000)
            progress(5, "Buscando canales en Telegram (mín. {} suscriptores)…".format(min_subs))
            found = client.search_channels(
                search_keywords,
                limit_per_keyword=15,
                min_subscribers=min_subs,
            )
            discovered_search = _register_new_candidates(repo, found, "auto_search")
            if discovered_search:
                log("Canales nuevos descubiertos por búsqueda: {}".format(len(discovered_search)))

        if canceled():
            return {"canceled": True}

        all_channels = {ch["identifier"]: ch for ch in repo.list_channels()}
        if channels_override:
            channels = list(channels_override)
        else:
            active_and_suspect = [
                ch["identifier"]
                for ch in all_channels.values()
                if ch["status"] in ("active", "suspect")
            ]
            # Also evaluate newly discovered / pending auto-search & backup candidates.
            pending_auto = [
                ch["identifier"]
                for ch in all_channels.values()
                if ch["status"] == "pending" and ch["source"] in ("auto_search", "backup")
            ][:MAX_AUTO_CANDIDATES_PER_SCAN]
            channels = list(dict.fromkeys(active_and_suspect + pending_auto))

        if not channels:
            return {
                "canceled": False,
                "no_channels": True,
                "accepted": [],
                "failures": [],
                "discovered_search": discovered_search,
                "discovered_backups": [],
                "m3u_path": config["m3u_path"],
            }

        progress(15, "Leyendo mensajes de {} canales…".format(len(channels)))
        messages = client.read_recent_messages(channels=channels)
        if canceled():
            return {"canceled": True}

        failures = list(client.failures)
        failed_channels = {item["channel"] for item in failures}
        for failure in failures:
            log("No se pudo leer el canal {}: {}".format(
                failure["channel"], failure["error"]))

        # Detect backup channels announced inside messages.
        backup_refs = extract_channel_references(messages)
        discovered_backups = _register_new_candidates(repo, backup_refs, "backup")
        if discovered_backups:
            log("Canales de respaldo detectados: {}".format(", ".join(discovered_backups)))

        urls = extract_links(messages)
        totals = {channel: 0 for channel in channels}
        valid = {channel: 0 for channel in channels}
        accepted_by_url = {}
        total = len(urls)

        for index, entry in enumerate(urls):
            if canceled():
                break
            source = entry.get("source", "")
            if source in totals:
                totals[source] += 1
            pct = 20 + int((index / max(total, 1)) * 75)
            progress(pct, "Comprobando enlaces ({}/{})…\n{}".format(
                index + 1, total, entry["url"][:90]))

            result = check_stream(entry["url"], config["timeout"])
            if not result["ok"]:
                continue

            if source in valid:
                valid[source] += 1

            ch_meta = all_channels.get(source, {})
            reliability = ch_meta.get("validity_rate")
            score = compute_quality_score(result, channel_reliability=reliability)
            display_name = ch_meta.get("display_name") or source or "Fuente de vídeo"

            quality_parts = []
            if result.get("quality"):
                quality_parts.append(result["quality"])
            if result.get("latency_ms"):
                quality_parts.append("{} ms".format(result["latency_ms"]))
            quality_label = " · ".join(quality_parts)

            candidate_entry = {
                "url": result["url"],
                "title": entry.get("title") or display_name,
                "quality": quality_label,
                "source": source,
                "group": "FUTBOL",
                "score": score,
                "bitrate_kbps": result.get("bitrate_kbps", 0),
                "latency_ms": result.get("latency_ms", 0),
            }
            dedupe_key = result["url"].lower()
            previous = accepted_by_url.get(dedupe_key)
            if previous is None or candidate_entry["score"] > previous["score"]:
                accepted_by_url[dedupe_key] = candidate_entry

        # A failed Telegram read is not evidence that the channel is inactive.
        for channel in channels:
            if channel not in failed_channels and channel in all_channels:
                repo.record_evaluation(channel, totals[channel], valid[channel])
                # Auto-promote discovered candidates that actually delivered working streams.
                meta = all_channels[channel]
                if (
                    meta["status"] == "pending"
                    and meta["source"] in ("auto_search", "backup")
                    and valid[channel] > 0
                ):
                    repo.set_status(channel, "active")

        transitions = repo.apply_lifecycle(exclude_identifiers=failed_channels)
        if transitions:
            log("Cambios de estado por inactividad: {}".format(transitions))

        accepted = rank_entries(list(accepted_by_url.values()))
        national = []
        radios = []
        if config.get("include_national_tv", True):
            progress(94, "Verificando televisiones nacionales (TDT)…")
            national = fetch_spanish_national_channels(timeout=config.get("timeout", 10))
        if config.get("include_national_radios", True):
            progress(96, "Verificando radios nacionales…")
            radios = fetch_spanish_radio_channels(timeout=config.get("timeout", 10))

        combined = national + radios + accepted
        if combined:
            progress(98, "Guardando lista M3U (TDT, RADIOS, FUTBOL)…")
            write_m3u(config["m3u_path"], combined)
            log("M3U creada en {} ({} TDT + {} RADIOS + {} FUTBOL)".format(
                config["m3u_path"], len(national), len(radios), len(accepted)))

        return {
            "canceled": False,
            "no_channels": False,
            "national": national,
            "radios": radios,
            "accepted": accepted,
            "failures": failures,
            "discovered_search": discovered_search,
            "discovered_backups": discovered_backups,
            "m3u_path": config["m3u_path"],
        }
    finally:
        client.close()
