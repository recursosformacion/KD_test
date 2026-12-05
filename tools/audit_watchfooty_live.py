#!/usr/bin/env python3
"""Live, non-invasive contract check for WatchFooty public match metadata."""
import json
import os
import sys
from collections import Counter
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resources.lib.watchfooty_api import API_URL, parse_watchfooty_matches


def main():
    request = Request(API_URL, headers={
        'User-Agent': 'MatchFinder-Live-Audit/1.0',
        'Accept': 'application/json',
    })
    with urlopen(request, timeout=20) as response:
        status = getattr(response, 'status', 200)
        content_type = response.headers.get('Content-Type', '')
        raw = response.read(4 * 1024 * 1024 + 1)
    if status != 200:
        raise SystemExit('WatchFooty API HTTP {}'.format(status))
    if len(raw) > 4 * 1024 * 1024:
        raise SystemExit('WatchFooty response exceeds 4 MiB')
    if 'json' not in content_type.casefold():
        raise SystemExit('Unexpected Content-Type: {}'.format(content_type))
    payload = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(payload, list):
        raise SystemExit('Expected documented top-level JSON array; got {}'.format(type(payload).__name__))
    candidates = parse_watchfooty_matches(payload)
    match_count = len(payload)
    stream_count = sum(len(row.get('streams') or []) for row in payload if isinstance(row, dict))
    hosts = Counter(row['url'].split('/')[2].casefold() for row in candidates)
    print('HTTP: {}'.format(status))
    print('Content-Type: {}'.format(content_type))
    print('Matches in response: {}'.format(match_count))
    print('Streams published: {}'.format(stream_count))
    print('Usable HTTP(S) candidate rows: {}'.format(len(candidates)))
    print('Embed hosts: {}'.format(', '.join('{} ({})'.format(host, count) for host, count in hosts.most_common(10)) or 'none'))
    if match_count == 0:
        raise SystemExit('API reachable, but current response contains no matches; no source sample to validate')
    if stream_count == 0 or not candidates:
        raise SystemExit('API reachable but no usable stream candidates were published')
    if any(row['url_kind'] != 'player_page' for row in candidates):
        raise SystemExit('A WatchFooty URL was incorrectly classified as direct media')
    if any(row['legal_status'] != 'unknown' for row in candidates):
        raise SystemExit('Unexpected legal classification; candidates must remain amber')
    print('PASS: live API schema and embed classification confirmed; no player URLs were resolved or modified.')


if __name__ == '__main__':
    main()