# -*- coding: utf-8 -*-
"""SQLite repository for the user-managed Telegram channel catalogue and keyword sets."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

STATUSES = ("pending", "active", "suspect", "archived")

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
    """Normalize @usernames, numeric IDs and public t.me links."""
    value = (identifier or "").strip()
    if not value:
        raise ValueError("El identificador del canal no puede estar vacío.")
    if "://" in value:
        parts = urlsplit(value)
        hosts = ("t.me", "www.t.me", "telegram.me", "www.telegram.me")
        if parts.scheme not in ("http", "https") or parts.netloc.lower() not in hosts:
            raise ValueError("Solo se admiten identificadores o enlaces públicos t.me.")
        value = parts.path.strip("/").split("/")[0]
    value = value.lstrip("@").strip()
    if not value or any(ch.isspace() for ch in value):
        raise ValueError("Identificador de canal no válido.")
    return value if value.isdigit() or value.startswith("-") else value.casefold()


class ChannelRepository:
    """Small SQLite data layer; lifecycle transitions never delete rows."""
    def __init__(self, database_path):
        self.database_path = database_path
        parent = os.path.dirname(os.path.abspath(database_path))
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        self._initialize()

    @contextmanager
    def _connect(self):
        """Open a connection, commit/rollback the transaction and always close it.

        sqlite3's own context manager only handles the transaction and leaves
        the connection open, which keeps the database file locked on Windows.
        """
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
            # Migrate existing databases created before the subscribers column existed.
            columns = {
                row["name"]
                for row in db.execute("PRAGMA table_info(channels)").fetchall()
            }
            if "subscribers" not in columns:
                db.execute("ALTER TABLE channels ADD COLUMN subscribers INTEGER NOT NULL DEFAULT 0")

            db.execute("CREATE INDEX IF NOT EXISTS idx_channels_status ON channels(status)")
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

    @staticmethod
    def _row(row):
        return dict(row) if row is not None else None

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

    def add_channel(self, identifier, display_name="", source="manual", subscribers=0):
        """Add or update a channel explicitly selected by the user (never duplicates)."""
        return self._upsert(identifier, display_name, source, "active", subscribers=subscribers)

    def add_candidate(self, identifier, display_name="", source="user", subscribers=0):
        """Queue or update a candidate for evaluation without activating it."""
        return self._upsert(identifier, display_name, source, "pending", subscribers=subscribers)

    def _upsert(self, identifier, display_name, source, status, subscribers=0):
        key, now = normalize_channel(identifier), _iso()
        subs = max(0, int(subscribers or 0))
        with self._connect() as db:
            db.execute("""
                INSERT INTO channels(identifier, display_name, source, status, subscribers, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(identifier) DO UPDATE SET
                    display_name = CASE WHEN excluded.display_name != '' THEN excluded.display_name ELSE channels.display_name END,
                    subscribers = CASE WHEN excluded.subscribers > 0 THEN excluded.subscribers ELSE channels.subscribers END,
                    updated_at = excluded.updated_at,
                    status = CASE WHEN excluded.status = 'active' THEN 'active' ELSE channels.status END,
                    archived_at = CASE WHEN excluded.status = 'active' THEN NULL ELSE channels.archived_at END
            """, (key, (display_name or "").strip(), (source or "manual").strip(), status, subs, now, now))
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
        """Explicit removal requested by the user; never called by lifecycle."""
        key = normalize_channel(identifier)
        with self._connect() as db:
            cursor = db.execute("DELETE FROM channels WHERE identifier = ?", (key,))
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
