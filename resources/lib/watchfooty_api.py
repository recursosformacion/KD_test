# -*- coding: utf-8 -*-
"""Read WatchFooty public match metadata as unverified MatchFinder candidates.

This importer records provider-published URLs as candidates only. It does not
resolve embeds, follow player chains, decrypt tokens, or claim legal authorization.
"""
import json
import os
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

API_URL = 'https://api.watchfooty.st/api/v1/matches/football'
CACHE_TTL_SECONDS = 180
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
USER_AGENT = 'MatchFinder-Kodi/0.10.26'


def _valid_http_url(value):
    try:
        parsed = urlsplit(str(value or '').strip())
        return parsed.scheme in ('http', 'https') and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return False


def _url_kind(url, stream):
    # WatchFooty documents these URLs as embeds to be integrated unchanged.
    # A filename suffix is not evidence that the endpoint is a direct media file.
    return 'player_page'


def parse_watchfooty_matches(payload):
    if isinstance(payload, dict):
        payload = payload.get('matches') or payload.get('data') or []
    if not isinstance(payload, list):
        return []
    rows = []
    for match in payload:
        if not isinstance(match, dict) or str(match.get('sport') or 'football').casefold() not in ('football', 'soccer'):
            continue
        teams = match.get('teams') or {}
        home = (teams.get('home') or {}).get('name') or ''
        away = (teams.get('away') or {}).get('name') or ''
        title = str(match.get('title') or '').strip() or '{} vs {}'.format(home, away)
        if not home or not away:
            continue
        for stream in match.get('streams') or []:
            if not isinstance(stream, dict) or stream.get('nsfw'):
                continue
            # The documented API returns absolute embed URLs. Do not turn a
            # missing/relative value into the WatchFooty homepage or guess a host.
            url = str(stream.get('url') or '').strip()
            if not _valid_http_url(url):
                continue
            rows.append({
                'title': title,
                'source_channel': 'WatchFooty API · {} · {}'.format(stream.get('quality') or 'calidad s/d', stream.get('language') or 'idioma s/d'),
                'url': url,
                'status': 'pending',
                'availability': 'unknown',
                'provider': 'watchfooty_api',
                'provider_event_id': str(match.get('matchId') or ''),
                'url_kind': _url_kind(url, stream),
                'legal_status': 'unknown',
                'source_scope': 'event',
                'source_scope_reason': '',
                'event_home': home,
                'event_away': away,
                'event_timestamp': match.get('timestamp'),
            })
    owners = {}
    for row in rows:
        owners.setdefault(row['url'].casefold(), set()).add((row['event_home'].casefold(), row['event_away'].casefold()))
    for row in rows:
        if len(owners.get(row['url'].casefold(), ())) > 1:
            row['source_scope'] = 'shared'
            row['source_scope_reason'] = 'La misma URL figura asociada a varios encuentros en WatchFooty.'
    return rows


def fetch_watchfooty_candidates(cache_path, timeout=10, force=False):
    cached = ''
    if cache_path and os.path.isfile(cache_path):
        try:
            with open(cache_path, 'r', encoding='utf-8') as stream:
                cached = stream.read(MAX_RESPONSE_BYTES + 1)
        except (OSError, UnicodeError):
            cached = ''
    if cached and not force and len(cached) <= MAX_RESPONSE_BYTES:
        try:
            payload = json.loads(cached)
            if time.time() - os.path.getmtime(cache_path) <= CACHE_TTL_SECONDS:
                return parse_watchfooty_matches(payload)
        except (ValueError, OSError):
            pass
    request = Request(API_URL, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError('La respuesta de WatchFooty supera el límite permitido.')
        text = raw.decode('utf-8-sig')
        payload = json.loads(text)
        if cache_path:
            parent = os.path.dirname(os.path.abspath(cache_path))
            if not os.path.isdir(parent):
                os.makedirs(parent)
            with open(cache_path, 'w', encoding='utf-8') as stream:
                stream.write(text)
        return parse_watchfooty_matches(payload)
    except Exception:
        if cached:
            try:
                return parse_watchfooty_matches(json.loads(cached))
            except ValueError:
                pass
        raise