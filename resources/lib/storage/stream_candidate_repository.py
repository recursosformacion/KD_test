# -*- coding: utf-8 -*-
"""Persistence for independently discovered stream candidates."""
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


class StreamCandidateMixin:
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
