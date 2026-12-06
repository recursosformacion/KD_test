# -*- coding: utf-8 -*-
"""Channel lookup, filtering, facets and evaluation history."""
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


class ChannelCatalogQueryMixin:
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
    
    def evaluation_history(self, identifier, limit=50):
        key = normalize_channel(identifier)
        with self._connect() as db:
            rows = db.execute("""
                SELECT e.* FROM channel_evaluations e
                JOIN channels c ON c.id = e.channel_id
                WHERE c.identifier = ? ORDER BY e.checked_at DESC, e.id DESC LIMIT ?
            """, (key, max(1, min(int(limit), 500)))).fetchall()
            return [self._row(row) for row in rows]
