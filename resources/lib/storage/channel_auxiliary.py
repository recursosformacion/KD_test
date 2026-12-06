# -*- coding: utf-8 -*-
"""Telegram invite and keyword-set persistence."""
import json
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


class ChannelAuxiliaryMixin:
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
