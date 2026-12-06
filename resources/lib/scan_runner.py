# -*- coding: utf-8 -*-
"""Execute Telegram discovery, stream checks and channel lifecycle updates."""
from resources.lib.classifier import classify_channel
from resources.lib.link_extractor import extract_links, extract_telegram_references
from resources.lib.quality_checker import check_stream, compute_quality_score
from resources.lib.storage.channel_repository import normalize_channel
from resources.lib.telegram_client import TelegramSource
from resources.lib.utils import log
from resources.lib.scan_discovery import (
    DEFAULT_MAX_DISCOVERY_DEPTH,
    DEFAULT_MAX_RESOLVE_PER_SCAN,
    _register_new_candidates,
    resolve_discovered_references,
)
from resources.lib.scan_export import _export_scan_results

DEFAULT_MAX_CHANNELS_PER_SCAN = 50
DEFAULT_MAX_MESSAGES_PER_CHANNEL = 300

def run_scan(
    config,
    repo,
    gui=None,
    interactive=True,
    channels_override=None,
    refresh_tdt_radios=False,
    on_progress=None,
    is_canceled=None,
):
    """Discover channels, resolve t.me refs, verify streams, classify and write M3U."""
    progress = on_progress or (lambda pct, msg: None)
    canceled = is_canceled or (lambda: False)

    max_channels = int(config.get("max_channels_per_scan") or DEFAULT_MAX_CHANNELS_PER_SCAN)
    max_depth = int(config.get("max_discovery_depth", DEFAULT_MAX_DISCOVERY_DEPTH))
    max_messages = int(config.get("max_messages_per_channel") or DEFAULT_MAX_MESSAGES_PER_CHANNEL)

    client = TelegramSource(config, gui=gui, interactive=interactive)
    messages = []
    urls = []
    discovered_search = []
    discovered_backups = []
    discovered_invites = []
    try:
        search_keywords = repo.active_keywords(config.get("search_keywords"))
        if channels_override is None and config.get("auto_discover") and search_keywords:
            min_subs = config.get("min_subscribers", 0)
            progress(5, "Buscando canales en Telegram (mín. {} suscriptores)…".format(min_subs))
            found = client.search_channels(
                search_keywords,
                limit_per_keyword=30,
                min_subscribers=min_subs,
            )
            discovered_search = _register_new_candidates(repo, found, "auto_search", discovery_depth=0)
            if discovered_search:
                log("Canales nuevos descubiertos por búsqueda: {}".format(len(discovered_search)))

        if canceled():
            return {"canceled": True}

        all_channels = {ch["identifier"]: ch for ch in repo.list_channels()}
        if channels_override:
            channels = list(channels_override)
        else:
            telegram_channels = [
                ch for ch in all_channels.values()
                if ch.get("source_type") in ("telegram", "manual")
            ]
            active_and_suspect = [
                ch["identifier"]
                for ch in telegram_channels
                if ch["status"] in ("active", "suspect")
            ]
            pending_auto = [
                ch["identifier"]
                for ch in telegram_channels
                if ch["status"] == "pending"
            ]
            channels = list(dict.fromkeys(active_and_suspect + pending_auto))[:max_channels]

        failures = []
        removed_dead = []
        removed_stale = []
        rejection_counts = {}
        accepted_by_url = {}

        if channels:
            progress(15, "Leyendo mensajes de {} canales…".format(len(channels)))
            messages = client.read_recent_messages(
                channels=channels,
                limit_per_channel=max_messages,
            )
            if canceled():
                return {"canceled": True}

            failures = list(client.failures)
            failed_channels = {item["channel"] for item in failures}
            for failure in failures:
                if failure.get("permanent"):
                    if repo.remove_channel(failure["channel"]):
                        removed_dead.append(failure["channel"])
                        log("Canal inexistente eliminado automáticamente: {}".format(failure["channel"]))
                else:
                    log("No se pudo leer el canal {}: {}".format(
                        failure["channel"], failure["error"]))

            # Extract, classify and resolve Telegram references (4.1 - 4.5).
            refs = extract_telegram_references(messages)
            # Follow public/private message URLs only if the existing account can read them.
            # No invite acceptance, group joining or access-control bypass is attempted.
            linked_messages = client.read_linked_messages(refs, max_links=30)
            if linked_messages:
                messages.extend(linked_messages)
                refs = extract_telegram_references(messages)
                log("Publicaciones enlazadas accesibles leídas: {}".format(len(linked_messages)))
            discovered_backups, discovered_invites = resolve_discovered_references(
                refs,
                repo,
                client,
                max_depth=max_depth,
                max_resolve=DEFAULT_MAX_RESOLVE_PER_SCAN,
            )
            if discovered_backups:
                log("Canales públicos resueltos y añadidos como pendientes: {}".format(
                    ", ".join(discovered_backups)))
            if discovered_invites:
                log("Invitaciones privadas detectadas (requieren intervención del usuario): {}".format(
                    len(discovered_invites)))

            urls = extract_links(messages)
            totals = {channel: 0 for channel in channels}
            valid = {channel: 0 for channel in channels}
            best_by_channel = {}
            total = len(urls)

            for index, entry in enumerate(urls):
                if canceled():
                    break
                source = entry.get("source", "")
                if source in totals:
                    totals[source] += 1
                pct = 20 + int((index / max(total, 1)) * 70)
                progress(pct, "Comprobando enlaces ({}/{})…\n{}".format(
                    index + 1, total, entry["url"][:90]))

                result = check_stream(entry["url"], config["timeout"])
                if not result["ok"]:
                    reason = result.get("availability") or "invalid_html"
                    rejection_counts[reason] = rejection_counts.get(reason, 0) + 1
                    # Keep discovered web addresses visible in the Football manager,
                    # even when they are not direct playable streams. They remain
                    # pending and are never exported to the M3U as playable entries.
                    source_meta = all_channels.get(source, {})
                    rejected_category = (
                        source_meta.get("category")
                        if source_meta.get("category") == "FUTBOL"
                        else "FUTBOL"
                    )
                    repo.upsert_stream_candidate(
                        entry["url"],
                        title=entry.get("title") or source_meta.get("display_name") or entry["url"],
                        source_channel=source,
                        category=rejected_category,
                        availability=reason,
                        error=result.get("error", reason),
                    )
                    continue

                if source in valid:
                    valid[source] += 1

                ch_meta = all_channels.get(source, {})
                reliability = ch_meta.get("validity_rate")
                score = compute_quality_score(result, channel_reliability=reliability)
                display_name = ch_meta.get("display_name") or source or "Fuente de vídeo"

                if ch_meta.get("category_locked") and ch_meta.get("category"):
                    category = ch_meta["category"]
                elif ch_meta.get("category") == "FUTBOL":
                    # Preserve the Football source context. Generic channel names
                    # and short posts must not hide discovered URLs under OTRAS.
                    category = "FUTBOL"
                else:
                    category, _ = classify_channel(
                        title=display_name,
                        text=entry.get("message_text", ""),
                        source_type="telegram",
                    )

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
                    "group": category,
                    "is_radio": category == "RADIOS",
                    "score": score,
                    "bitrate_kbps": result.get("bitrate_kbps", 0),
                    "latency_ms": result.get("latency_ms", 0),
                    "availability": result.get("availability", "hls"),
                }
                # Keep every distinct emission as its own persistent candidate.
                # The repository preserves the user's status on subsequent discoveries.
                repo.upsert_stream_candidate(
                    result["url"],
                    title=candidate_entry["title"],
                    source_channel=source,
                    category=category,
                    availability=result.get("availability", "unknown"),
                    error="",
                    auto_activate=(category == "FUTBOL"),
                )
                dedupe_key = result["url"].lower()
                previous = accepted_by_url.get(dedupe_key)
                if previous is None or candidate_entry["score"] > previous["score"]:
                    accepted_by_url[dedupe_key] = candidate_entry

                prev_ch = best_by_channel.get(source)
                if source and (prev_ch is None or candidate_entry["score"] > prev_ch["score"]):
                    best_by_channel[source] = candidate_entry

            # Record evaluations and auto-activate verified candidates that delivered working streams.
            for channel in channels:
                if channel not in failed_channels and channel in all_channels:
                    repo.record_evaluation(channel, totals[channel], valid[channel])
                    meta = all_channels[channel]
                    best = best_by_channel.get(channel)
                    if best:
                        repo.update_availability(channel, best["availability"], stream_url=best["url"])

            transitions = repo.apply_lifecycle(exclude_identifiers=failed_channels)
            if transitions:
                log("Cambios de estado por inactividad: {}".format(transitions))

            removed_stale = repo.prune_stale_channels(
                max_inactive_days=180,
                exclude_identifiers=failed_channels,
            )
            if removed_stale:
                log("Canales eliminados por >6 meses sin enlaces válidos: {}".format(
                    ", ".join(removed_stale)))
            if rejection_counts:
                log("Resumen de enlaces descartados: {}".format(rejection_counts))

        return _export_scan_results(
            config, repo, accepted_by_url, progress, refresh_tdt_radios,
            channels, messages, urls, failures, removed_dead, removed_stale,
            rejection_counts, discovered_search, discovered_backups, discovered_invites,
        )
    finally:
        client.close()
