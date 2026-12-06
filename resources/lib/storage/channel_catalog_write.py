# -*- coding: utf-8 -*-
"""Channel creation and catalogue mutation operations."""
from resources.lib.storage.channel_repository_core import (
    AVAILABILITY_STATES,
    SOURCE_TYPES,
    STATUSES,
    _dedupe_keywords,
    _iso,
    _utc_now,
    normalize_channel,
    normalize_category,
)


class ChannelCatalogWriteMixin:
    def add_channel(self, identifier, display_name="", source="manual", subscribers=0, **meta):
        """Add or update an active channel explicitly selected by the user."""
        source_type = meta.pop("source_type", "manual" if source == "manual" else "telegram")
        return self._upsert(
            identifier, display_name, source, "active",
            subscribers=subscribers, source_type=source_type, **meta
        )
    
    def add_candidate(self, identifier, display_name="", source="user", subscribers=0, **meta):
        """Queue or update a candidate for evaluation without activating it."""
        source_type = meta.pop("source_type", "telegram")
        return self._upsert(
            identifier, display_name, source, "pending",
            subscribers=subscribers, source_type=source_type, **meta
        )
    
    def upsert_catalog_channel(self, item):
        """Insert or update a catalog channel (TDT, radio, directory, official)."""
        return self._upsert(
            identifier=item["identifier"],
            display_name=item.get("display_name") or item.get("title") or "",
            source=item.get("source") or "directory",
            status=item.get("status") or "active",
            subscribers=item.get("subscribers", 0),
            country=item.get("country", ""),
            region=item.get("region", ""),
            language=item.get("language", ""),
            category=item.get("category", "OTRAS"),
            topic=item.get("topic", ""),
            source_type=item.get("source_type", "official"),
            stream_url=item.get("stream_url") or item.get("url") or "",
            tvg_id=item.get("tvg_id", ""),
            tvg_logo=item.get("tvg_logo", ""),
            is_radio=item.get("is_radio", False),
            availability=item.get("availability", "unknown"),
            discovery_depth=item.get("discovery_depth", 0),
        )
    
    def _upsert(
        self,
        identifier,
        display_name,
        source,
        status,
        subscribers=0,
        country="",
        region="",
        language="",
        category="",
        topic="",
        source_type="telegram",
        stream_url="",
        tvg_id="",
        tvg_logo="",
        is_radio=False,
        availability="unknown",
        discovery_depth=0,
    ):
        key, now = normalize_channel(identifier), _iso()
        subs = max(0, int(subscribers or 0))
        cat = normalize_category(category) if category else "OTRAS"
        stype = source_type if source_type in SOURCE_TYPES else "telegram"
        avail = availability if availability in AVAILABILITY_STATES else "unknown"
        depth = max(0, int(discovery_depth or 0))
        radio_flag = 1 if (is_radio or cat == "RADIOS") else 0
    
        with self._connect() as db:
            db.execute("""
                INSERT INTO channels(
                    identifier, display_name, source, status, subscribers,
                    country, region, language, category, topic, source_type,
                    stream_url, tvg_id, tvg_logo, is_radio, availability,
                    discovery_depth, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(identifier) DO UPDATE SET
                    display_name = CASE WHEN excluded.display_name != '' THEN excluded.display_name ELSE channels.display_name END,
                    subscribers = CASE WHEN excluded.subscribers > 0 THEN excluded.subscribers ELSE channels.subscribers END,
                    country = CASE WHEN excluded.country != '' THEN excluded.country ELSE channels.country END,
                    region = CASE WHEN excluded.region != '' THEN excluded.region ELSE channels.region END,
                    language = CASE WHEN excluded.language != '' THEN excluded.language ELSE channels.language END,
                    category = CASE WHEN channels.category_locked = 1 THEN channels.category
                                    WHEN ? != '' THEN excluded.category
                                    ELSE channels.category END,
                    topic = CASE WHEN channels.category_locked = 1 THEN channels.topic
                                 WHEN excluded.topic != '' THEN excluded.topic
                                 ELSE channels.topic END,
                    stream_url = CASE WHEN excluded.stream_url != '' THEN excluded.stream_url ELSE channels.stream_url END,
                    tvg_id = CASE WHEN excluded.tvg_id != '' THEN excluded.tvg_id ELSE channels.tvg_id END,
                    tvg_logo = CASE WHEN excluded.tvg_logo != '' THEN excluded.tvg_logo ELSE channels.tvg_logo END,
                    is_radio = CASE WHEN excluded.is_radio = 1 THEN 1 ELSE channels.is_radio END,
                    availability = CASE WHEN excluded.availability != 'unknown' THEN excluded.availability ELSE channels.availability END,
                    updated_at = excluded.updated_at,
                    status = CASE WHEN excluded.status = 'active' THEN 'active' ELSE channels.status END,
                    archived_at = CASE WHEN excluded.status = 'active' THEN NULL ELSE channels.archived_at END
            """, (
                key,
                (display_name or "").strip(),
                (source or "manual").strip(),
                status,
                subs,
                (country or "").strip(),
                (region or "").strip(),
                (language or "").strip(),
                cat,
                (topic or "").strip(),
                stype,
                (stream_url or "").strip(),
                (tvg_id or "").strip(),
                (tvg_logo or "").strip(),
                radio_flag,
                avail,
                depth,
                now,
                now,
                (category or "").strip(),
            ))
            return self._row(db.execute("SELECT * FROM channels WHERE identifier = ?", (key,)).fetchone())
    
    def set_category(self, identifier, category, topic=None, lock=True):
        """Manually assign a channel category (locked so auto-classification respects it)."""
        key = normalize_channel(identifier)
        cat = normalize_category(category)
        now = _iso()
        radio_flag = 1 if cat == "RADIOS" else 0
        with self._connect() as db:
            if topic is not None:
                cursor = db.execute(
                    "UPDATE channels SET category = ?, topic = ?, is_radio = ?, category_locked = ?, updated_at = ? WHERE identifier = ?",
                    (cat, (topic or "").strip(), radio_flag, 1 if lock else 0, now, key),
                )
            else:
                cursor = db.execute(
                    "UPDATE channels SET category = ?, is_radio = ?, category_locked = ?, updated_at = ? WHERE identifier = ?",
                    (cat, radio_flag, 1 if lock else 0, now, key),
                )
            if not cursor.rowcount:
                raise KeyError("Canal no registrado: {}".format(key))
            return self._row(db.execute("SELECT * FROM channels WHERE identifier = ?", (key,)).fetchone())
    
    def set_favorite(self, identifier, is_favorite):
        key, now = normalize_channel(identifier), _iso()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE channels SET is_favorite = ?, updated_at = ? WHERE identifier = ?",
                (1 if is_favorite else 0, now, key),
            )
            if not cursor.rowcount:
                raise KeyError("Canal no registrado: {}".format(key))
            return self._row(db.execute("SELECT * FROM channels WHERE identifier = ?", (key,)).fetchone())
    
    def update_availability(self, identifier, availability, stream_url=None):
        """Record stream availability without deleting or archiving on temporary errors."""
        if availability not in AVAILABILITY_STATES:
            raise ValueError("Estado de disponibilidad desconocido: {}".format(availability))
        key, now = normalize_channel(identifier), _iso()
        with self._connect() as db:
            if stream_url:
                cursor = db.execute(
                    "UPDATE channels SET availability = ?, stream_url = ?, last_checked_at = ?, updated_at = ? WHERE identifier = ?",
                    (availability, stream_url.strip(), now, now, key),
                )
            else:
                cursor = db.execute(
                    "UPDATE channels SET availability = ?, last_checked_at = ?, updated_at = ? WHERE identifier = ?",
                    (availability, now, now, key),
                )
            if not cursor.rowcount:
                raise KeyError("Canal no registrado: {}".format(key))
            return self._row(db.execute("SELECT * FROM channels WHERE identifier = ?", (key,)).fetchone())
    
    def record_evaluation(self, identifier, total_links, valid_links, checked_at=None):
        total_links, valid_links = int(total_links), int(valid_links)
        if total_links < 0 or valid_links < 0 or valid_links > total_links:
            raise ValueError("El número de enlaces válidos debe estar entre cero y el total.")
        key, checked = normalize_channel(identifier), _iso(checked_at)
        rate = float(valid_links) / total_links if total_links else 0.0
        with self._connect() as db:
            row = db.execute("SELECT id FROM channels WHERE identifier = ?", (key,)).fetchone()
            if row is None:
                raise KeyError("Canal no registrado: {}".format(key))
            db.execute("""
                UPDATE channels SET last_checked_at = ?, last_total_links = ?,
                    last_valid_links = ?, validity_rate = ?,
                    last_valid_link_at = CASE WHEN ? > 0 THEN ? ELSE last_valid_link_at END,
                    updated_at = ?
                WHERE id = ?
            """, (checked, total_links, valid_links, rate, valid_links, checked, checked, row["id"]))
            db.execute("""
                INSERT INTO channel_evaluations(channel_id, checked_at, total_links, valid_links, validity_rate)
                VALUES (?, ?, ?, ?, ?)
            """, (row["id"], checked, total_links, valid_links, rate))
            return self._row(db.execute("SELECT * FROM channels WHERE id = ?", (row["id"],)).fetchone())
