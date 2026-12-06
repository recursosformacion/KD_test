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


class ChannelRepositoryCore:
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
