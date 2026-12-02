# -*- coding: utf-8 -*-
"""Shared discovery, t.me resolution, stream verification, ranking and M3U generation."""
from resources.lib.classifier import classify_channel
from resources.lib.link_extractor import extract_links, extract_telegram_references
from resources.lib.m3u_writer import write_m3u
from resources.lib.national_tv import (
    fetch_spanish_national_channels,
    fetch_spanish_radio_channels,
)
from resources.lib.quality_checker import check_stream, compute_quality_score
from resources.lib.storage.channel_repository import normalize_channel
from resources.lib.telegram_client import TelegramSource
from resources.lib.utils import log

DEFAULT_MAX_CHANNELS_PER_SCAN = 50
DEFAULT_MAX_DISCOVERY_DEPTH = 1
DEFAULT_MAX_RESOLVE_PER_SCAN = 10
DEFAULT_MAX_MESSAGES_PER_CHANNEL = 300


def _register_new_candidates(repo, items, source_label, discovery_depth=0):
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
            category = item.get("category", "")
            topic = item.get("topic", "")
        else:
            raw_id = str(item)
            display_name = ""
            subscribers = 0
            category = ""
            topic = ""
        try:
            norm = normalize_channel(raw_id)
        except ValueError:
            continue
        if not category and source_label in ("auto_search", "discovered", "backup"):
            # This scanner is the Football discovery workflow: keep its Telegram
            # sources and their emissions in the Football catalogue even when
            # the source's display name is generic (e.g. "TV en directo").
            category, topic = "FUTBOL", "Fútbol"
        elif not category:
            category, topic = classify_channel(
                title=display_name or norm,
                source_type="telegram",
            )
        is_new = norm not in existing
        repo.add_candidate(
            norm,
            display_name,
            source_label,
            subscribers=subscribers,
            category=category,
            topic=topic,
            source_type="telegram",
            discovery_depth=discovery_depth,
        )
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


def resolve_discovered_references(
    refs,
    repo,
    client,
    max_depth=DEFAULT_MAX_DISCOVERY_DEPTH,
    max_resolve=DEFAULT_MAX_RESOLVE_PER_SCAN,
):
    """Resolve extracted t.me references with cycle prevention and bounded depth.

    - Private invitations (t.me/+HASH, joinchat) are recorded separately for user
      intervention and NEVER auto-joined.
    - Public channel references are resolved via Telegram to confirm they are
      accessible public channels/groups before registering as pending candidates.
    """
    invites_recorded = []
    for inv in refs.get("invites", []):
        try:
            repo.record_invite(inv["invite_hash"], inv["url"], inv.get("source", ""))
            invites_recorded.append(inv["url"])
        except Exception as exc:
            log("No se pudo registrar invitación {}: {}".format(inv.get("url"), exc))

    existing_map = {ch["identifier"]: ch for ch in repo.list_channels()}
    added_candidates = []
    resolved_count = 0
    visited = set()

    for ref in refs.get("public_channels", []):
        username = ref["username"]
        if username in visited or username in existing_map:
            continue
        visited.add(username)

        parent = existing_map.get(ref.get("source", ""))
        parent_depth = int((parent or {}).get("discovery_depth") or 0)
        next_depth = parent_depth + 1
        if next_depth > max_depth:
            continue
        if resolved_count >= max_resolve:
            break

        resolved_count += 1
        info = client.resolve_reference(username)
        if info.get("kind") == "rate_limited":
            break
        if not info.get("ok") or info.get("kind") not in ("channel", "group"):
            continue

        parent_category = (parent or {}).get("category", "")
        if parent_category == "FUTBOL":
            category, topic = "FUTBOL", "Fútbol"
        else:
            category, topic = classify_channel(
                title=info.get("display_name") or info["identifier"],
                source_type="telegram",
            )
        repo.add_candidate(
            info["identifier"],
            info.get("display_name", ""),
            "discovered",
            subscribers=info.get("subscribers", 0),
            category=category,
            topic=topic,
            source_type="telegram",
            discovery_depth=next_depth,
        )
        existing_map[info["identifier"]] = {"discovery_depth": next_depth}
        added_candidates.append(info["identifier"])

    return added_candidates, invites_recorded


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
                        # A source that has delivered a verified stream is no longer
                        # an unverified pending source. Never override archived/suspect
                        # states or any other explicit channel-management decision.
                        if meta.get("status") == "pending":
                            repo.set_status(channel, "active")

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

        # Backfill valid streams discovered by older addon versions. This makes
        # verified pending emissions available to the M3U without user-by-user activation.
        promoted_legacy = repo.activate_verified_pending_stream_candidates("FUTBOL")
        if promoted_legacy:
            log("Emisiones de Fútbol verificadas recuperadas de pendientes: {}".format(promoted_legacy))

        accepted = rank_entries(list(accepted_by_url.values()))
        pending_futbol = repo.list_stream_candidates(category="FUTBOL", status="pending", limit=2000)
        active_futbol = repo.list_stream_candidates(category="FUTBOL", status="active", limit=2000)
        log("Fútbol: {} direcciones pendientes, {} activas; {} enlaces web aceptados en esta pasada.".format(
            len(pending_futbol), len(active_futbol), len(accepted_by_url)))
        # Only user-activated stream candidates are exported to the football M3U group.
        saved_futbol = [
            item for item in repo.list_stream_candidates(category="FUTBOL", status="active", limit=500)
            if item.get("availability") in ("hls", "direct_stream")
        ]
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

        combined = order_m3u_entries(
            futbol_entries + national + other_telegram_entries + saved_other + radios,
            priority_groups=config.get("group_order") or DEFAULT_GROUP_ORDER,
        )
        if combined:
            progress(98, "Guardando lista M3U (FUTBOL, Nacional, Cataluña y resto)…")
            write_m3u(config["m3u_path"], combined)
            log("M3U creada en {} ({} TDT + {} RADIOS + {} FUTBOL + {} OTRAS)".format(
                config["m3u_path"],
                len(national),
                len(radios),
                len(futbol_entries),
                len(other_telegram_entries) + len(saved_other),
            ))

        return {
            "canceled": False,
            "no_channels": not channels and not combined,
            "national": national,
            "radios": radios,
            "accepted": accepted,
            "futbol": futbol_entries,
            "pending_futbol": pending_futbol,
            "active_futbol": active_futbol,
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
            "m3u_path": config["m3u_path"],
        }
    finally:
        client.close()
