# -*- coding: utf-8 -*-
"""SQLite repository for the worldwide channel catalogue, keyword sets and invites."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from resources.lib.classifier import CATEGORIES, normalize_category

STATUSES = ("pending", "active", "suspect", "archived")
SOURCE_TYPES = ("manual", "telegram", "official", "directory")
AVAILABILITY_STATES = (
    "unknown",
    "direct_stream",
    "hls",
    "web_platform",
    "unavailable",
    "invalid_html",
)

BUILTIN_KEYWORD_SETS = (
    ("Español", (
        "fútbol en vivo",
        "partido en directo",
        "streaming fútbol",
        "ver fútbol",
        "LaLiga directo",
    )),
    ("Inglés", (
        "football stream",
        "live football",
        "soccer stream",
        "match stream",
        "live match",
    )),
    ("Francés", (
        "foot streaming",
        "match en direct",
        "foot en direct",
    )),
    ("Portugués", (
        "futebol ao vivo",
        "jogo ao vivo",
    )),
    ("BARÇA", (
        "Barça live",
        "Barcelona stream",
        "FCB en vivo",
        "Barça directo",
        "Blaugrana stream",
        "Culé live",
    )),
    ("Generales", (
        "Champions League stream",
        "LaLiga stream",
        "Copa del Rey directo",
        "UEFA stream",
    )),
)

# Columns added to `channels` in v0.5+ and v0.8+ (migrated idempotently).
CHANNEL_MIGRATION_COLUMNS = (
    ("subscribers", "INTEGER NOT NULL DEFAULT 0"),
    ("country", "TEXT NOT NULL DEFAULT ''"),
    ("region", "TEXT NOT NULL DEFAULT ''"),
    ("language", "TEXT NOT NULL DEFAULT ''"),
    ("category", "TEXT NOT NULL DEFAULT 'OTRAS'"),
    ("topic", "TEXT NOT NULL DEFAULT ''"),
    ("source_type", "TEXT NOT NULL DEFAULT 'telegram'"),
    ("stream_url", "TEXT NOT NULL DEFAULT ''"),
    ("tvg_id", "TEXT NOT NULL DEFAULT ''"),
    ("tvg_logo", "TEXT NOT NULL DEFAULT ''"),
    ("is_radio", "INTEGER NOT NULL DEFAULT 0"),
    ("is_favorite", "INTEGER NOT NULL DEFAULT 0"),
    ("availability", "TEXT NOT NULL DEFAULT 'unknown'"),
    ("discovery_depth", "INTEGER NOT NULL DEFAULT 0"),
    ("category_locked", "INTEGER NOT NULL DEFAULT 0"),
)


def _utc_now():
    return datetime.now(timezone.utc)


def _iso(value=None):
    value = value or _utc_now()
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def _dedupe_keywords(keywords):
    cleaned = []
    seen = set()
    for raw in (keywords or []):
        word = str(raw or "").strip()
        if not word:
            continue
        key = word.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(word)
    return cleaned


def normalize_channel(identifier):
    """Normalize @usernames, numeric IDs, public t.me links and catalog IDs."""
    value = (identifier or "").strip()
    if not value:
        raise ValueError("El identificador del canal no puede estar vacío.")
    if "://" in value:
        parts = urlsplit(value)
        hosts = ("t.me", "www.t.me", "telegram.me", "www.telegram.me")
        if parts.scheme not in ("http", "https") or parts.netloc.lower() not in hosts:
            raise ValueError("Solo se admiten identificadores o enlaces públicos t.me.")
        segments = [seg for seg in parts.path.strip("/").split("/") if seg]
        if not segments:
            raise ValueError("Identificador de canal no válido.")
        if segments[0].lower() == "s" and len(segments) >= 2:
            value = segments[1]
        else:
            value = segments[0]
    value = value.lstrip("@").strip()
    if not value or any(ch.isspace() for ch in value):
        raise ValueError("Identificador de canal no válido.")
    return value if value.isdigit() or value.startswith("-") else value.casefold()


class ChannelRepository:
    """Local SQLite persistence for channels, evaluations, keyword sets and invites."""
    def __init__(self, database_path):
        self.database_path = database_path
        parent = os.path.dirname(os.path.abspath(database_path))
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        self._initialize()

    @contextmanager
    def _connect(self):
        """Open a connection, commit/rollback the transaction and always close it."""
        db = sqlite3.connect(self.database_path, timeout=15)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.row_factory = sqlite3.Row
            with db:
                yield db
        finally:
            db.close()

    def _initialize(self):
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    identifier TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'manual',
                    status TEXT NOT NULL DEFAULT 'active',
                    subscribers INTEGER NOT NULL DEFAULT 0,
                    country TEXT NOT NULL DEFAULT '',
                    region TEXT NOT NULL DEFAULT '',
                    language TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'OTRAS',
                    topic TEXT NOT NULL DEFAULT '',
                    source_type TEXT NOT NULL DEFAULT 'telegram',
                    stream_url TEXT NOT NULL DEFAULT '',
                    tvg_id TEXT NOT NULL DEFAULT '',
                    tvg_logo TEXT NOT NULL DEFAULT '',
                    is_radio INTEGER NOT NULL DEFAULT 0,
                    is_favorite INTEGER NOT NULL DEFAULT 0,
                    availability TEXT NOT NULL DEFAULT 'unknown',
                    discovery_depth INTEGER NOT NULL DEFAULT 0,
                    category_locked INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_checked_at TEXT,
                    last_valid_link_at TEXT,
                    last_total_links INTEGER NOT NULL DEFAULT 0,
                    last_valid_links INTEGER NOT NULL DEFAULT 0,
                    validity_rate REAL,
                    archived_at TEXT,
                    CHECK(status IN ('pending', 'active', 'suspect', 'archived')),
                    CHECK(last_total_links >= 0),
                    CHECK(last_valid_links >= 0),
                    CHECK(last_valid_links <= last_total_links)
                )
            """)
            existing_columns = {
                row["name"]
                for row in db.execute("PRAGMA table_info(channels)").fetchall()
            }
            for col_name, col_def in CHANNEL_MIGRATION_COLUMNS:
                if col_name not in existing_columns:
                    db.execute("ALTER TABLE channels ADD COLUMN {} {}".format(col_name, col_def))

            db.execute("CREATE INDEX IF NOT EXISTS idx_channels_status ON channels(status)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_channels_category ON channels(category, country, region)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_channels_favorite ON channels(is_favorite)")
            db.execute("""
                CREATE TABLE IF NOT EXISTS channel_evaluations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
                    checked_at TEXT NOT NULL,
                    total_links INTEGER NOT NULL,
                    valid_links INTEGER NOT NULL,
                    validity_rate REAL NOT NULL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_evaluations_channel_date ON channel_evaluations(channel_id, checked_at)")

            db.execute("""
                CREATE TABLE IF NOT EXISTS keyword_sets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    keywords_json TEXT NOT NULL,
                    is_builtin INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            now = _iso()
            for name, keywords in BUILTIN_KEYWORD_SETS:
                db.execute("""
                    INSERT OR IGNORE INTO keyword_sets(name, keywords_json, is_builtin, enabled, created_at, updated_at)
                    VALUES (?, ?, 1, 1, ?, ?)
                """, (name, json.dumps(list(keywords), ensure_ascii=False), now, now))


            db.execute("""
                CREATE TABLE IF NOT EXISTS stream_candidates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL DEFAULT '',
                    source_channel TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'FUTBOL',
                    availability TEXT NOT NULL DEFAULT 'unknown',
                    status TEXT NOT NULL DEFAULT 'pending',
                    discovered_at TEXT NOT NULL,
                    last_checked_at TEXT,
                    last_error TEXT NOT NULL DEFAULT '',
                    CHECK(status IN ('pending', 'active', 'disabled', 'rejected'))
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_stream_candidates_status ON stream_candidates(status, category)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_stream_candidates_source ON stream_candidates(source_channel)")

            db.execute("""
                CREATE TABLE IF NOT EXISTS telegram_invites (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invite_hash TEXT NOT NULL UNIQUE,
                    url TEXT NOT NULL,
                    source_channel TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending_user',
                    discovered_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK(status IN ('pending_user', 'dismissed'))
                )
            """)

    @staticmethod
    def _row(row):
        if row is None:
            return None
        data = dict(row)
        for bool_field in ("is_radio", "is_favorite", "category_locked"):
            if bool_field in data:
                data[bool_field] = bool(data[bool_field])
        return data

    @staticmethod
    def _keyword_set_row(row):
        if row is None:
            return None
        data = dict(row)
        try:
            keywords = json.loads(data.pop("keywords_json") or "[]")
        except ValueError:
            keywords = []
        data["keywords"] = [str(k) for k in keywords if str(k).strip()]
        data["is_builtin"] = bool(data["is_builtin"])
        data["enabled"] = bool(data["enabled"])
        return data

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

    def get_channel(self, identifier):
        key = normalize_channel(identifier)
        with self._connect() as db:
            return self._row(db.execute("SELECT * FROM channels WHERE identifier = ?", (key,)).fetchone())

    def list_channels(self, status=None):
        if status is not None and status not in STATUSES:
            raise ValueError("Estado de canal desconocido: {}".format(status))
        with self._connect() as db:
            query = "SELECT * FROM channels"
            args = ()
            if status:
                query += " WHERE status = ?"
                args = (status,)
            rows = db.execute(query + " ORDER BY status, identifier", args).fetchall()
            return [self._row(row) for row in rows]

    def query_channels(
        self,
        category=None,
        country=None,
        region=None,
        language=None,
        topic=None,
        query=None,
        favorites_only=False,
        playable_only=False,
        status=None,
        source_type=None,
        limit=50,
        offset=0,
    ):
        """Filtered, paginated channel lookup for hierarchical Kodi navigation."""
        clauses = []
        args = []
        if category:
            clauses.append("category = ?")
            args.append(normalize_category(category))
        if country:
            clauses.append("LOWER(country) = LOWER(?)")
            args.append(country.strip())
        if region is not None and region != "":
            clauses.append("LOWER(region) = LOWER(?)")
            args.append(region.strip())
        if language:
            clauses.append("LOWER(language) LIKE LOWER(?)")
            args.append("%{}%".format(language.strip()))
        if topic:
            clauses.append("LOWER(topic) = LOWER(?)")
            args.append(topic.strip())
        if favorites_only:
            clauses.append("is_favorite = 1")
        if playable_only:
            clauses.append("stream_url != ''")
        if status:
            if status not in STATUSES:
                raise ValueError("Estado de canal desconocido: {}".format(status))
            clauses.append("status = ?")
            args.append(status)
        if source_type:
            clauses.append("source_type = ?")
            args.append(source_type)
        if query:
            like = "%{}%".format(query.strip())
            clauses.append(
                "(LOWER(display_name) LIKE LOWER(?) OR LOWER(identifier) LIKE LOWER(?) "
                "OR LOWER(topic) LIKE LOWER(?) OR LOWER(country) LIKE LOWER(?) "
                "OR LOWER(region) LIKE LOWER(?))"
            )
            args.extend([like, like, like, like, like])

        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        lim = max(1, min(int(limit), 500))
        off = max(0, int(offset))
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM channels" + where +
                " ORDER BY is_favorite DESC, CASE availability WHEN 'hls' THEN 0 WHEN 'direct_stream' THEN 1 WHEN 'unknown' THEN 2 ELSE 3 END, display_name COLLATE NOCASE, identifier"
                " LIMIT ? OFFSET ?",
                args + [lim, off],
            ).fetchall()
            return [self._row(row) for row in rows]

    def list_facets(self, field, category=None, country=None, status=None):
        """Return distinct (value, count) pairs for hierarchical browsing."""
        allowed = {"country", "region", "language", "topic", "category"}
        if field not in allowed:
            raise ValueError("Campo de faceta no válido: {}".format(field))
        clauses = ["{} != ''".format(field)]
        args = []
        if category:
            clauses.append("category = ?")
            args.append(normalize_category(category))
        if country:
            clauses.append("LOWER(country) = LOWER(?)")
            args.append(country.strip())
        if status:
            clauses.append("status = ?")
            args.append(status)
        where = " WHERE " + " AND ".join(clauses)
        with self._connect() as db:
            rows = db.execute(
                "SELECT {f} AS value, COUNT(*) AS count FROM channels{w} "
                "GROUP BY {f} ORDER BY count DESC, {f} COLLATE NOCASE".format(f=field, w=where),
                args,
            ).fetchall()
            return [{"value": row["value"], "count": row["count"]} for row in rows]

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

    def evaluation_history(self, identifier, limit=50):
        key = normalize_channel(identifier)
        with self._connect() as db:
            rows = db.execute("""
                SELECT e.* FROM channel_evaluations e
                JOIN channels c ON c.id = e.channel_id
                WHERE c.identifier = ? ORDER BY e.checked_at DESC, e.id DESC LIMIT ?
            """, (key, max(1, min(int(limit), 500)))).fetchall()
            return [self._row(row) for row in rows]

    def apply_lifecycle(self, now=None, suspect_after_days=14, archive_after_days=30, exclude_identifiers=None):
        """Mark inactive channels suspect/archive; retain rows for recovery."""
        if suspect_after_days < 1 or archive_after_days <= suspect_after_days:
            raise ValueError("Los umbrales deben cumplir 1 <= sospechoso < archivado.")
        current = now or _utc_now()
        if isinstance(current, str):
            current = datetime.fromisoformat(current.replace("Z", "+00:00"))
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        current = current.astimezone(timezone.utc)
        changed = []
        excluded = {normalize_channel(value) for value in (exclude_identifiers or [])}
        with self._connect() as db:
            rows = db.execute("SELECT * FROM channels WHERE status IN ('active', 'suspect')").fetchall()
            for row in rows:
                if row["identifier"] in excluded:
                    continue
                reference = row["last_valid_link_at"] or row["created_at"]
                activity = datetime.fromisoformat(reference.replace("Z", "+00:00"))
                age = current - activity
                if age >= timedelta(days=archive_after_days):
                    status, archived_at = "archived", _iso(current)
                elif age >= timedelta(days=suspect_after_days):
                    status, archived_at = "suspect", None
                else:
                    status, archived_at = "active", None
                if status != row["status"]:
                    db.execute("UPDATE channels SET status = ?, archived_at = ?, updated_at = ? WHERE id = ?",
                               (status, archived_at, _iso(current), row["id"]))
                    changed.append({"identifier": row["identifier"], "from": row["status"], "to": status})
        return changed

    def set_status(self, identifier, status):
        """Change a channel state explicitly from the Kodi management screen."""
        if status not in STATUSES:
            raise ValueError("Estado de canal desconocido: {}".format(status))
        key, now = normalize_channel(identifier), _iso()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE channels SET status = ?, archived_at = ?, updated_at = ? WHERE identifier = ?",
                (status, now if status == "archived" else None, now, key),
            )
            if not cursor.rowcount:
                raise KeyError("Canal no registrado: {}".format(key))
            return self._row(db.execute(
                "SELECT * FROM channels WHERE identifier = ?", (key,)
            ).fetchone())

    def remove_channel(self, identifier):
        """Explicit removal requested by the user or automatic dead-channel cleanup."""
        key = normalize_channel(identifier)
        with self._connect() as db:
            cursor = db.execute("DELETE FROM channels WHERE identifier = ?", (key,))
            return cursor.rowcount > 0

    def prune_stale_channels(self, now=None, max_inactive_days=180, exclude_identifiers=None):
        """Remove Telegram/manual channels with no valid links for more than max_inactive_days."""
        if max_inactive_days < 30:
            raise ValueError("El umbral de borrado debe ser de al menos 30 días.")
        current = now or _utc_now()
        if isinstance(current, str):
            current = datetime.fromisoformat(current.replace("Z", "+00:00"))
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        current = current.astimezone(timezone.utc)

        excluded = {normalize_channel(value) for value in (exclude_identifiers or [])}
        removed = []
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, identifier, created_at, last_valid_link_at FROM channels "
                "WHERE source_type IN ('telegram', 'manual') AND is_favorite = 0"
            ).fetchall()
            for row in rows:
                if row["identifier"] in excluded:
                    continue
                reference = row["last_valid_link_at"] or row["created_at"]
                activity = datetime.fromisoformat(reference.replace("Z", "+00:00"))
                if current - activity >= timedelta(days=max_inactive_days):
                    db.execute("DELETE FROM channels WHERE id = ?", (row["id"],))
                    removed.append(row["identifier"])
        return removed

    # --- Private Telegram invitations (never auto-joined) ---

    def record_invite(self, invite_hash, url, source_channel=""):
        clean_hash = (invite_hash or "").strip()
        if not clean_hash:
            raise ValueError("Hash de invitación vacío.")
        now = _iso()
        with self._connect() as db:
            db.execute("""
                INSERT INTO telegram_invites(invite_hash, url, source_channel, status, discovered_at, updated_at)
                VALUES (?, ?, ?, 'pending_user', ?, ?)
                ON CONFLICT(invite_hash) DO UPDATE SET
                    url = excluded.url,
                    source_channel = CASE WHEN excluded.source_channel != '' THEN excluded.source_channel ELSE telegram_invites.source_channel END,
                    updated_at = excluded.updated_at
            """, (clean_hash, (url or "").strip(), (source_channel or "").strip(), now, now))
            return dict(db.execute("SELECT * FROM telegram_invites WHERE invite_hash = ?", (clean_hash,)).fetchone())

    def list_invites(self, status="pending_user"):
        with self._connect() as db:
            if status:
                rows = db.execute(
                    "SELECT * FROM telegram_invites WHERE status = ? ORDER BY discovered_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = db.execute("SELECT * FROM telegram_invites ORDER BY discovered_at DESC").fetchall()
            return [dict(row) for row in rows]

    def dismiss_invite(self, invite_hash):
        now = _iso()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE telegram_invites SET status = 'dismissed', updated_at = ? WHERE invite_hash = ?",
                (now, (invite_hash or "").strip()),
            )
            return cursor.rowcount > 0

    # --- Keyword sets (built-in presets + user-named custom sets) ---

    def list_keyword_sets(self, enabled_only=False):
        with self._connect() as db:
            query = "SELECT * FROM keyword_sets"
            if enabled_only:
                query += " WHERE enabled = 1"
            rows = db.execute(query + " ORDER BY is_builtin DESC, id ASC").fetchall()
            return [self._keyword_set_row(row) for row in rows]

    def save_keyword_set(self, name, keywords, enabled=True):
        """Create or update a named custom keyword set."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("El nombre del conjunto no puede estar vacío.")
        clean_keywords = _dedupe_keywords(keywords)
        if not clean_keywords:
            raise ValueError("Debes indicar al menos una palabra clave.")
        now = _iso()
        payload = json.dumps(clean_keywords, ensure_ascii=False)
        with self._connect() as db:
            existing = db.execute(
                "SELECT id, is_builtin FROM keyword_sets WHERE name = ?",
                (clean_name,),
            ).fetchone()
            if existing and existing["is_builtin"]:
                raise ValueError("No se puede sobrescribir el conjunto predefinido '{}'.".format(clean_name))
            db.execute("""
                INSERT INTO keyword_sets(name, keywords_json, is_builtin, enabled, created_at, updated_at)
                VALUES (?, ?, 0, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    keywords_json = excluded.keywords_json,
                    enabled = excluded.enabled,
                    updated_at = excluded.updated_at
            """, (clean_name, payload, 1 if enabled else 0, now, now))
            return self._keyword_set_row(
                db.execute("SELECT * FROM keyword_sets WHERE name = ?", (clean_name,)).fetchone()
            )

    def add_words_to_keyword_set(self, name, extra_words):
        """Append words to any existing keyword set (built-in or custom)."""
        clean_name = (name or "").strip()
        now = _iso()
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM keyword_sets WHERE name = ?",
                (clean_name,),
            ).fetchone()
            if row is None:
                raise KeyError("Conjunto de palabras clave no encontrado: {}".format(clean_name))
            current = self._keyword_set_row(row)["keywords"]
            merged = _dedupe_keywords(current + list(extra_words or []))
            db.execute(
                "UPDATE keyword_sets SET keywords_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(merged, ensure_ascii=False), now, row["id"]),
            )
            return self._keyword_set_row(
                db.execute("SELECT * FROM keyword_sets WHERE id = ?", (row["id"],)).fetchone()
            )

    def set_keyword_set_enabled(self, name, enabled):
        clean_name = (name or "").strip()
        now = _iso()
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE keyword_sets SET enabled = ?, updated_at = ? WHERE name = ?",
                (1 if enabled else 0, now, clean_name),
            )
            if not cursor.rowcount:
                raise KeyError("Conjunto de palabras clave no encontrado: {}".format(clean_name))
            return self._keyword_set_row(
                db.execute("SELECT * FROM keyword_sets WHERE name = ?", (clean_name,)).fetchone()
            )

    def delete_keyword_set(self, name):
        clean_name = (name or "").strip()
        with self._connect() as db:
            row = db.execute(
                "SELECT id, is_builtin FROM keyword_sets WHERE name = ?",
                (clean_name,),
            ).fetchone()
            if row is None:
                return False
            if row["is_builtin"]:
                raise ValueError("Los conjuntos predefinidos no se pueden eliminar (puedes desactivarlos).")
            db.execute("DELETE FROM keyword_sets WHERE id = ?", (row["id"],))
            return True

    def active_keywords(self, extra_keywords=None):
        """Return deduplicated keywords from all enabled sets plus optional extras."""
        combined = []
        for kset in self.list_keyword_sets(enabled_only=True):
            combined.extend(kset["keywords"])
        combined.extend(extra_keywords or [])
        return _dedupe_keywords(combined)


    # --- Independent stream candidates discovered in Telegram publications ---

    def upsert_stream_candidate(self, url, title="", source_channel="", category="FUTBOL",
                                availability="unknown", error="", auto_activate=False):
        """Persist a discovered URL, optionally activating a newly verified stream.

        Automatic activation only promotes pending candidates. Explicit user choices
        (active, disabled or rejected) are preserved on every subsequent discovery.
        """
        clean_url = (url or "").strip()
        if not clean_url or not clean_url.lower().startswith(("http://", "https://")):
            raise ValueError("La dirección de emisión debe ser HTTP/HTTPS.")
        cat = normalize_category(category) if category else "FUTBOL"
        now = _iso()
        with self._connect() as db:
            db.execute("""
                INSERT INTO stream_candidates(
                    url, title, source_channel, category, availability, status,
                    discovered_at, last_checked_at, last_error
                ) VALUES (?, ?, ?, ?, ?, CASE WHEN ? = 1 THEN 'active' ELSE 'pending' END, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    title = CASE WHEN excluded.title != '' THEN excluded.title ELSE stream_candidates.title END,
                    source_channel = CASE WHEN excluded.source_channel != '' THEN excluded.source_channel ELSE stream_candidates.source_channel END,
                    category = excluded.category,
                    availability = excluded.availability,
                    last_checked_at = excluded.last_checked_at,
                    last_error = excluded.last_error,
                    status = CASE
                        WHEN stream_candidates.status = 'pending'
                             AND ? = 1
                             AND excluded.availability IN ('hls', 'direct_stream')
                        THEN 'active'
                        ELSE stream_candidates.status
                    END
            """, (clean_url, (title or "").strip(), (source_channel or "").strip(),
                  cat, availability,
                  1 if auto_activate and cat == "FUTBOL" and availability in ("hls", "direct_stream") else 0,
                  now, now, (error or "")[:500],
                  1 if auto_activate and cat == "FUTBOL" and availability in ("hls", "direct_stream") else 0))
            return dict(db.execute("SELECT * FROM stream_candidates WHERE url = ?", (clean_url,)).fetchone())

    def activate_verified_pending_stream_candidates(self, category="FUTBOL"):
        """Promote previously pending candidates already verified as playable streams.

        This is a safe one-time/backfill operation on every scan: explicit user
        choices (disabled/rejected) are never changed, and web/unknown URLs stay pending.
        """
        cat = normalize_category(category) if category else "FUTBOL"
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE stream_candidates SET status = 'active' "
                "WHERE category = ? AND status = 'pending' "
                "AND availability IN ('hls', 'direct_stream')",
                (cat,),
            )
            return cursor.rowcount

    def list_stream_candidates(self, category=None, status=None, limit=500):
        clauses, args = [], []
        if category:
            clauses.append("category = ?")
            args.append(normalize_category(category))
        if status:
            if status not in ("pending", "active", "disabled", "rejected"):
                raise ValueError("Estado de emisión desconocido.")
            clauses.append("status = ?")
            args.append(status)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM stream_candidates" + where +
                " ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END, discovered_at DESC LIMIT ?",
                args + [max(1, min(int(limit), 2000))]
            ).fetchall()
            return [dict(row) for row in rows]

    def set_stream_candidate_status(self, url, status):
        if status not in ("pending", "active", "disabled", "rejected"):
            raise ValueError("Estado de emisión desconocido.")
        with self._connect() as db:
            cur = db.execute("UPDATE stream_candidates SET status = ? WHERE url = ?",
                             (status, (url or "").strip()))
            if not cur.rowcount:
                raise KeyError("Emisión no registrada.")
            return dict(db.execute("SELECT * FROM stream_candidates WHERE url = ?",
                                   ((url or "").strip(),)).fetchone())

    def remove_stream_candidate(self, url):
        with self._connect() as db:
            cur = db.execute("DELETE FROM stream_candidates WHERE url = ?", ((url or "").strip(),))
            return cur.rowcount > 0
