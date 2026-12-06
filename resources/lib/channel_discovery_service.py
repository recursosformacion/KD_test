# -*- coding: utf-8 -*-
"""Pure application helpers for Telegram channel discovery."""


def deduplicate_keywords(keywords):
    """Preserve first-seen spelling and order while deduplicating case-insensitively."""
    result = []
    seen = set()
    for word in keywords or []:
        value = str(word or "").strip()
        key = value.casefold()
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def build_discovery_result_labels(results, existing_identifiers=()):
    """Build the exact labels shown when selecting Telegram search results."""
    existing = set(existing_identifiers or ())
    labels = []
    for item in results or []:
        identifier = str(item["identifier"] or "").lstrip("@")
        labels.append(
            "{} (@{}) — {} suscr.{}".format(
                item["display_name"],
                identifier,
                item["subscribers"],
                " [ya guardado]" if item["identifier"] in existing else "",
            )
        )
    return labels


def save_selected_discovery_channels(repository, results, selected_indices):
    """Persist only selected search results, preserving their Telegram metadata."""
    saved = 0
    for index in selected_indices or []:
        item = results[index]
        repository.add_channel(
            item["identifier"],
            item["display_name"],
            "search",
            subscribers=item["subscribers"],
        )
        saved += 1
    return saved
