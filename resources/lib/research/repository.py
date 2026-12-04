# -*- coding: utf-8 -*-
"""Independent evidence store for the LaLiga research area.

This database is deliberately separate from channels.sqlite. It stores public
service references and research observations, never playable stream URLs.
"""
import hashlib
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

PLAYBACK_STATES = (
    "announced", "catalogued", "player_opened", "partial", "full",
    "no_access", "not_tested",
)
AUTH_STATES = ("unknown", "authorised", "unauthorised", "alleged")
ACCESS_METHODS = ("web", "app", "iptv", "p2p", "social", "other")
SERVICE_STATES = ("unverified", "observed", "historical", "blocked")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalise_domain(value):
    raw = (value or "").strip()
    if not raw:
        raise ValueError("Introduce el dominio o la página pública del servicio.")
    parsed = urlsplit(raw if "://" in raw else "https://" + raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("La referencia debe ser una dirección web HTTP o HTTPS.")
    host = parsed.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    if not host or any(ch.isspace() for ch in host):
        raise ValueError("Dominio no válido.")
    # Store only the public service origin, not a deep link or player endpoint.
    return host


def _public_reference(value):
    raw = (value or "").strip()
    if not raw:
        return ""
    parsed = urlsplit(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("La evidencia debe ser una página pública HTTP o HTTPS.")
    path = (parsed.path or "").lower()
    if re.search(r"\.(m3u8|mpd|m4s|ts|key|mp4|m4v|mpg|mpeg)(?:$|/)", path):
        raise ValueError("No se admiten direcciones de reproducción multimedia como evidencia pública.")
    if parsed.query and re.search(r"(token|sig|auth|key|expires|session)=", parsed.query, re.I):
        raise ValueError("No se admiten enlaces con parámetros de acceso o sesión.")
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, parsed.query, ""))


def evidence_fingerprint(value):
    """Return a stable SHA-256 fingerprint for a captured evidence file or note."""
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


class ResearchRepository:
    """SQLite persistence isolated from MatchFinder's existing channel catalogue."""

    def __init__(self, database_path):
        self.database_path = database_path
        parent = os.path.dirname(os.path.abspath(database_path))
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        self._initialize()

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def _initialize(self):
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS research_services (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE,
                    domain TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    service_type TEXT NOT NULL DEFAULT 'other',
                    state TEXT NOT NULL DEFAULT 'unverified',
                    authorisation TEXT NOT NULL DEFAULT 'unknown',
                    public_reference TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    first_seen TEXT NOT NULL,
                    last_seen TEXT NOT NULL,
                    UNIQUE(name, domain)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS research_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service_id INTEGER NOT NULL REFERENCES research_services(id) ON DELETE CASCADE,
                    competition TEXT NOT NULL DEFAULT 'LaLiga EA Sports',
                    match_name TEXT NOT NULL,
                    home_team TEXT NOT NULL DEFAULT '',
                    away_team TEXT NOT NULL DEFAULT '',
                    kickoff TEXT NOT NULL DEFAULT '',
                    observed_at TEXT NOT NULL,
                    country TEXT NOT NULL DEFAULT '',
                    access_method TEXT NOT NULL DEFAULT 'web',
                    registration_required INTEGER NOT NULL DEFAULT 0,
                    payment_required INTEGER NOT NULL DEFAULT 0,
                    vpn_used INTEGER NOT NULL DEFAULT 0,
                    playback_state TEXT NOT NULL DEFAULT 'not_tested',
                    duration_minutes INTEGER NOT NULL DEFAULT 0,
                    authorisation TEXT NOT NULL DEFAULT 'unknown',
                    evidence_reference TEXT NOT NULL DEFAULT '',
                    evidence_fingerprint TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    CHECK(playback_state IN ('announced','catalogued','player_opened','partial','full','no_access','not_tested')),
                    CHECK(authorisation IN ('unknown','authorised','unauthorised','alleged')),
                    CHECK(access_method IN ('web','app','iptv','p2p','social','other')),
                    CHECK(duration_minutes >= 0)
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_research_observations_match ON research_observations(kickoff, match_name)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_research_observations_service ON research_observations(service_id, observed_at)")

    def add_service(self, name, domain, service_type="other", state="unverified",
                    authorisation="unknown", public_reference="", notes=""):
        name = (name or "").strip()
        if not name:
            raise ValueError("El nombre del servicio es obligatorio.")
        domain = _normalise_domain(domain)
        if service_type not in ACCESS_METHODS:
            service_type = "other"
        if state not in SERVICE_STATES:
            raise ValueError("Estado del servicio no válido.")
        if authorisation not in AUTH_STATES:
            raise ValueError("Estado de autorización no válido.")
        reference = _public_reference(public_reference)
        now = _now()
        with self._connect() as db:
            db.execute("""
                INSERT INTO research_services
                (name, domain, service_type, state, authorisation, public_reference, notes, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(domain) DO UPDATE SET
                    name=excluded.name, service_type=excluded.service_type,
                    state=excluded.state, authorisation=excluded.authorisation,
                    public_reference=CASE WHEN excluded.public_reference != ''
                        THEN excluded.public_reference ELSE research_services.public_reference END,
                    notes=CASE WHEN excluded.notes != ''
                        THEN excluded.notes ELSE research_services.notes END,
                    last_seen=excluded.last_seen
            """, (name, domain, service_type, state, authorisation, reference, (notes or "").strip(), now, now))
            row = db.execute("SELECT * FROM research_services WHERE domain=?", (domain,)).fetchone()
            return dict(row)

    def list_services(self):
        with self._connect() as db:
            rows = db.execute("""
                SELECT s.*, COUNT(o.id) AS observations
                FROM research_services s
                LEFT JOIN research_observations o ON o.service_id=s.id
                GROUP BY s.id ORDER BY s.name COLLATE NOCASE
            """).fetchall()
            return [dict(row) for row in rows]

    def get_service(self, service_id):
        with self._connect() as db:
            row = db.execute("SELECT * FROM research_services WHERE id=?", (int(service_id),)).fetchone()
            return dict(row) if row else None

    def record_observation(self, service_id, match_name, home_team="", away_team="",
                           kickoff="", country="", access_method="web",
                           registration_required=False, payment_required=False,
                           vpn_used=False, playback_state="not_tested",
                           duration_minutes=0, authorisation="unknown",
                           evidence_reference="", notes=""):
        service_id = int(service_id)
        match_name = (match_name or "").strip()
        if not match_name:
            raise ValueError("El encuentro es obligatorio.")
        if access_method not in ACCESS_METHODS:
            raise ValueError("Método de acceso no válido.")
        if playback_state not in PLAYBACK_STATES:
            raise ValueError("Resultado de reproducción no válido.")
        if authorisation not in AUTH_STATES:
            raise ValueError("Estado de autorización no válido.")
        duration = max(0, int(duration_minutes or 0))
        reference = _public_reference(evidence_reference)
        fingerprint = evidence_fingerprint("\n".join((match_name, country or "", reference, notes or "")))
        with self._connect() as db:
            if not db.execute("SELECT 1 FROM research_services WHERE id=?", (service_id,)).fetchone():
                raise ValueError("El servicio seleccionado ya no existe.")
            cur = db.execute("""
                INSERT INTO research_observations
                (service_id, match_name, home_team, away_team, kickoff, observed_at,
                 country, access_method, registration_required, payment_required,
                 vpn_used, playback_state, duration_minutes, authorisation,
                 evidence_reference, evidence_fingerprint, notes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (service_id, match_name, home_team or "", away_team or "", kickoff or "",
                  _now(), country or "", access_method, int(bool(registration_required)),
                  int(bool(payment_required)), int(bool(vpn_used)), playback_state,
                  duration, authorisation, reference, fingerprint, (notes or "").strip()))
            return cur.lastrowid

    def list_observations(self, service_id=None, limit=200):
        with self._connect() as db:
            sql = """
                SELECT o.*, s.name AS service_name, s.domain AS service_domain
                FROM research_observations o
                JOIN research_services s ON s.id=o.service_id
            """
            args = []
            if service_id is not None:
                sql += " WHERE o.service_id=?"
                args.append(int(service_id))
            sql += " ORDER BY o.observed_at DESC, o.id DESC LIMIT ?"
            args.append(max(1, min(1000, int(limit))))
            return [dict(row) for row in db.execute(sql, args).fetchall()]
