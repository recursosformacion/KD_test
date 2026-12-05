#!/usr/bin/env python3
"""Live, non-invasive contract check for WatchFooty public match metadata."""
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resources.lib.watchfooty_api import API_URLS, parse_watchfooty_matches
from resources.lib.threecat_live import fetch_esport3_stream


def _fetch_date(date_value):
    last_error = None
    for api_url in API_URLS:
        url = api_url + '?' + urlencode({'date': date_value})
        request = Request(url, headers={
            'User-Agent': 'MatchFinder-Live-Audit/1.1',
            'Accept': 'application/json',
            'Referer': 'https://www.watchfooty.top/',
        })
        try:
            with urlopen(request, timeout=20) as response:
                status = getattr(response, 'status', 200)
                content_type = response.headers.get('Content-Type', '')
                raw = response.read(4 * 1024 * 1024 + 1)
            if status != 200:
                raise RuntimeError('WatchFooty API HTTP {}'.format(status))
            if len(raw) > 4 * 1024 * 1024:
                raise RuntimeError('WatchFooty response exceeds 4 MiB')
            if 'json' not in content_type.casefold():
                raise RuntimeError('Unexpected Content-Type: {}'.format(content_type))
            payload = json.loads(raw.decode('utf-8-sig'))
            if isinstance(payload, dict):
                payload = payload.get('matches') or payload.get('data') or []
            if not isinstance(payload, list):
                raise RuntimeError('Expected a JSON array or matches/data wrapper')
            return payload, content_type, url
        except Exception as exc:
            last_error = exc
            print('WatchFooty mirror failed {}: {}'.format(url, exc))
    raise RuntimeError('All WatchFooty API mirrors failed: {}'.format(last_error))

def _audit_official_esport3():
    """Check official CCMA HLS; report geo restrictions without masking other audits."""
    try:
        url = fetch_esport3_stream(timeout=20)
        request = Request(url, headers={
            'User-Agent': 'MatchFinder-Official-Source-Audit/1.0',
            'Accept': 'application/vnd.apple.mpegurl, application/x-mpegURL, */*',
            'Range': 'bytes=0-4095',
        })
        with urlopen(request, timeout=20) as response:
            payload = response.read(4096)
            content_type = response.headers.get('Content-Type', '')
        if not payload.lstrip().startswith(b'#EXTM3U'):
            raise RuntimeError('3Cat URL did not return an HLS playlist')
        host = url.split('/')[2]
        print('3Cat Esport3: official HLS reachable at {} ({})'.format(host, content_type))
        return True
    except Exception as exc:
        print('3Cat Esport3: unavailable from this runner/location: {}'.format(exc))
        return False


def main():
    _audit_official_esport3()
    today = datetime.now(timezone.utc).date()
    dates = [today.isoformat(), (today + timedelta(days=1)).isoformat()]
    all_matches = []
    content_types = set()
    for date_value in dates:
        rows, content_type, source_url = _fetch_date(date_value)
        content_types.add(content_type)
        all_matches.extend(rows)
        print('Date {}: {} matches via {}'.format(date_value, len(rows), source_url))

    # De-duplicate API rows by provider match identifier, preserving the
    # original response objects so the importer is tested against real data.
    unique = {}
    for row in all_matches:
        if isinstance(row, dict):
            key = str(row.get('matchId') or '') or json.dumps(row, sort_keys=True)
            unique[key] = row
    payload = list(unique.values())
    candidates = parse_watchfooty_matches(payload)
    match_count = len(payload)
    stream_count = sum(
        len(row.get('streams') or []) for row in payload if isinstance(row, dict)
    )
    hosts = Counter(row['url'].split('/')[2].casefold() for row in candidates)
    print('Content-Type: {}'.format(', '.join(sorted(content_types))))
    print('Unique matches: {}'.format(match_count))
    print('Streams published: {}'.format(stream_count))
    print('Usable HTTP(S) candidate rows: {}'.format(len(candidates)))
    print('Embed hosts: {}'.format(
        ', '.join('{} ({})'.format(host, count)
                  for host, count in hosts.most_common(10)) or 'none'
    ))
    if not candidates:
        raise SystemExit(
            'API reachable, but no usable absolute HTTP(S) football stream URLs were published'
        )
    if any(row['url_kind'] != 'player_page' for row in candidates):
        raise SystemExit('A WatchFooty URL was incorrectly classified as direct media')
    if any(row['legal_status'] != 'unknown' for row in candidates):
        raise SystemExit('Unexpected legal classification; candidates must remain amber')

    for row in candidates[:10]:
        print('FIXTURE: {} vs {} | timestamp={} | host={}'.format(
            row.get('event_home'), row.get('event_away'),
            row.get('event_timestamp'),
            row['url'].split('/')[2],
        ))
    print('PASS: live API dates, fixture metadata and embed URLs confirmed; '
          'no player URLs were resolved or modified.')


if __name__ == '__main__':
    main()
