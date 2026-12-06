# -*- coding: utf-8 -*-
"""Telegram candidate registration and bounded reference discovery."""
from resources.lib.classifier import classify_channel
from resources.lib.storage.channel_repository import normalize_channel
from resources.lib.utils import log

DEFAULT_MAX_DISCOVERY_DEPTH = 1
DEFAULT_MAX_RESOLVE_PER_SCAN = 10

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
