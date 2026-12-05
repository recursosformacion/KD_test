# -*- coding: utf-8 -*-
"""Read WatchFooty public match metadata as unverified MatchFinder candidates.

This importer records provider-published URLs as candidates only. It does not
resolve embeds, follow player chains, decrypt tokens, or claim legal authorization.
"""
import json
import os
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

API_URL = 'https://api.watchfooty.st/api/v1/matches/football'
API_URLS = (
    API_URL,
    'https://www.watchfooty.st/api/v1/matches/football',
)
CACHE_TTL_SECONDS = 180
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
USER_AGENT = 'MatchFinder-Kodi/0.10.33'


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
            quality = str(stream.get('quality') or '').strip()
            language = str(stream.get('language') or '').strip()
            source_details = [value for value in (
                quality,
                'Idioma: {}'.format(language) if language else '',
            ) if value]
            source_channel = 'WatchFooty API'
            if source_details:
                source_channel += ' · ' + ' · '.join(source_details)
            rows.append({
                'title': title,
                'source_channel': source_channel,
                'audio_language': str(stream.get('language') or '').strip(),
                'quality': str(stream.get('quality') or '').strip(),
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


def _read_cached_payload(cache_path):
    if not cache_path or not os.path.isfile(cache_path):
        return None, ''
    try:
        with open(cache_path, 'r', encoding='utf-8') as stream:
            cached = stream.read(MAX_RESPONSE_BYTES + 1)
        if not cached or len(cached) > MAX_RESPONSE_BYTES:
            return None, ''
        return json.loads(cached), cached
    except (OSError, UnicodeError, ValueError):
        return None, ''


def _fetch_date_payload(date_value, cache_path, timeout=10, force=False):
    cached_payload, cached_text = _read_cached_payload(cache_path)
    if cached_payload is not None and not force:
        try:
            if time.time() - os.path.getmtime(cache_path) <= CACHE_TTL_SECONDS:
                return cached_payload
        except OSError:
            pass

    last_error = None
    for api_url in API_URLS:
        url = api_url
        if date_value:
            url += '?' + urlencode({'date': date_value})
        request = Request(url, headers={
            'User-Agent': USER_AGENT,
            'Accept': 'application/json',
            'Referer': 'https://www.watchfooty.top/',
        })
        try:
            with urlopen(request, timeout=timeout) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise ValueError('La respuesta de WatchFooty supera el límite permitido.')
            text = raw.decode('utf-8-sig')
            payload = json.loads(text)
            if not isinstance(payload, (dict, list)):
                raise ValueError('La respuesta de WatchFooty no es JSON de partidos.')
            if cache_path:
                parent = os.path.dirname(os.path.abspath(cache_path))
                if not os.path.isdir(parent):
                    os.makedirs(parent)
                with open(cache_path, 'w', encoding='utf-8') as stream:
                    stream.write(text)
            return payload
        except Exception as exc:
            last_error = exc

    if cached_payload is not None:
        return cached_payload
    if last_error is not None:
        raise last_error
    raise RuntimeError('No hay mirrors disponibles para WatchFooty.')

def fetch_watchfooty_candidates(cache_path, timeout=10, force=False, dates=None):
    """Fetch default current window or explicit UTC calendar dates from WatchFooty.

    A per-date cache prevents one day's response from replacing another. The API
    documents a 12h-past/12h-future default window, so fixture dates from ESPN
    must be requested explicitly to cover the full schedule.
    """
    normalized_dates = []
    for value in dates or []:
        date_value = str(value or '').strip()[:10]
        if len(date_value) == 10 and date_value[4] == '-' and date_value[7] == '-':
            if date_value not in normalized_dates:
                normalized_dates.append(date_value)
    # No explicit dates retains the provider's documented rolling default.
    requests = normalized_dates or ['']
    all_rows = []
    seen = set()
    for date_value in requests:
        suffix = date_value or 'rolling'
        dated_cache = cache_path
        if dated_cache and date_value:
            dated_cache = '{}.{}.json'.format(cache_path, date_value)
        payload = _fetch_date_payload(
            date_value, dated_cache, timeout=timeout, force=force
        )
        for row in parse_watchfooty_matches(payload):
            identity = (row.get('provider_event_id'), row.get('url', '').casefold())
            if identity in seen:
                continue
            seen.add(identity)
            all_rows.append(row)

    owners = {}
    for row in all_rows:
        owners.setdefault(row['url'].casefold(), set()).add(
            (row['event_home'].casefold(), row['event_away'].casefold())
        )
    for row in all_rows:
        if len(owners.get(row['url'].casefold(), ())) > 1:
            row['source_scope'] = 'shared'
            row['source_scope_reason'] = 'La misma URL figura asociada a varios encuentros en WatchFooty.'
    return all_rows
