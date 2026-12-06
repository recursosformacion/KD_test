# -*- coding: utf-8 -*-
"""Channel lifecycle, status transitions and stale-record cleanup."""
from datetime import datetime, timedelta, timezone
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


class ChannelLifecycleMixin:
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
