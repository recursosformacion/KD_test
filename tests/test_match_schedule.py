# -*- coding: utf-8 -*-
import unittest
from datetime import datetime, timezone

from resources.lib.match_schedule import MATCH_SCHEDULE_CACHE_TTL_SECONDS, parse_espn_scoreboard, source_matches_event, matching_stream_candidates, matching_unverified_candidates, broadcast_matches_event, broadcast_stream_matches_event, team_name_matches_filter, candidates_without_event_match, matches_on_local_date, _mark_stale_live_matches_completed


class MatchScheduleTests(unittest.TestCase):
    def test_espn_calendar_cache_is_three_minutes(self):
        self.assertEqual(MATCH_SCHEDULE_CACHE_TTL_SECONDS, 180)

    def test_stale_live_fixture_is_marked_completed_after_four_hours(self):
        now_ts = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc).timestamp()
        matches = [{
            "state": "in",
            "kickoff_utc": "2026-12-04T19:00:00Z",
        }]
        _mark_stale_live_matches_completed(matches, now_ts=now_ts)
        self.assertEqual(matches[0]["state"], "post")

    def test_recent_live_fixture_is_not_marked_completed(self):
        now_ts = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc).timestamp()
        matches = [{
            "state": "in",
            "kickoff_utc": "2026-12-04T22:30:00Z",
        }]
        _mark_stale_live_matches_completed(matches, now_ts=now_ts)
        self.assertEqual(matches[0]["state"], "in")

    def test_espn_explicit_completion_overrides_live_state(self):
        payload = {
            "events": [{
                "id": "finished-1",
                "name": "Barcelona vs Celta",
                "date": "2026-12-04T20:00:00Z",
                "status": {"type": {
                    "state": "in",
                    "completed": True,
                    "shortDetail": "Final",
                }},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Celta Vigo"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload)[0]
        self.assertEqual(event["state"], "post")

    def setUp(self):
        self.match = {
            "name": "Barcelona vs. Paris Saint-Germain",
            "home_team": "FC Barcelona",
            "away_team": "Paris Saint-Germain",
            "teams": ["FC Barcelona", "Paris Saint-Germain"],
        }

    def test_matches_source_that_names_both_opponents(self):
        candidate = {"title": "Barcelona vs PSG - live stream", "source_channel": "Football"}
        self.assertTrue(source_matches_event(candidate, self.match))

    def test_does_not_match_opponents_by_a_shared_word_only(self):
        match = {
            "home_team": "FC Barcelona",
            "away_team": "Real Sociedad",
            "teams": ["FC Barcelona", "Real Sociedad"],
        }
        candidate = {
            "title": "FC Barcelona vs Real Madrid - live",
            "source_channel": "DaddyLive M3U",
        }
        self.assertFalse(source_matches_event(candidate, match))

    def test_matches_real_provider_abbreviations_for_known_clubs(self):
        cases = [
            ("Borussia Mönchengladbach", "M'gladbach"),
            ("Manchester City", "Man City"),
            ("Manchester United", "Man Utd"),
            ("Nottingham Forest", "Nottingham"),
            ("New England Revolution", "New England"),
            ("Sporting Lisbon", "Sporting CP"),
            ("AFC Bournemouth", "Bournemouth"),
            ("Hull City", "Hull"),
            ("Leeds United", "Leeds"),
            ("Ipswich Town", "Ipswich"),
            ("Brighton and Hove Albion", "Brighton"),
            ("Como 1907", "Como"),
            ("Bayer 04 Leverkusen", "Bayer Leverkusen"),
            ("Queens Park Rangers", "QPR"),
            ("Rayo Vallecano", "Rayo"),
        ]
        for scoreboard_name, provider_name in cases:
            with self.subTest(scoreboard_name=scoreboard_name):
                match = {
                    "home_team": scoreboard_name,
                    "away_team": "Chelsea",
                    "teams": [scoreboard_name, "Chelsea"],
                }
                candidate = {
                    "title": "{} vs Chelsea".format(provider_name),
                    "source_channel": "ZeroStreams",
                }
                self.assertTrue(source_matches_event(candidate, match))

    def test_alias_matching_does_not_match_generic_shared_tokens(self):
        match = {
            "home_team": "Manchester City",
            "away_team": "Real Sociedad",
            "teams": ["Manchester City", "Real Sociedad"],
        }
        candidate = {
            "title": "Manchester United vs Real Madrid",
            "source_channel": "ZeroStreams",
        }
        self.assertFalse(source_matches_event(candidate, match))

    def test_matches_complete_opponent_names(self):
        match = {
            "home_team": "FC Barcelona",
            "away_team": "Real Sociedad",
            "teams": ["FC Barcelona", "Real Sociedad"],
        }
        candidate = {
            "title": "Barcelona vs Real Sociedad - live",
            "source_channel": "Football",
        }
        self.assertTrue(source_matches_event(candidate, match))

    def test_legacy_iptv_org_candidate_is_not_misrepresented_as_match_stream(self):
        candidate = {
            "status": "active",
            "availability": "hls",
            "source_channel": "iptv-org · LaLiga TV",
            "title": "Barcelona vs PSG — LaLiga TV",
            "url": "https://example.org/channel.m3u8",
        }
        self.assertEqual(matching_stream_candidates(self.match, [candidate]), [])

    def test_legacy_esport3_candidate_is_not_misrepresented_as_match_stream(self):
        candidate = {
            "status": "active",
            "availability": "hls",
            "source_channel": "3Cat Esport3",
            "title": "Barcelona vs PSG — Esport3",
            "url": "https://directes-tv-int.3catdirectes.cat/live-content/esport3-hls/master.m3u8",
        }
        self.assertEqual(matching_stream_candidates(self.match, [candidate]), [])

    def test_linear_channel_candidate_is_not_misrepresented_as_match_stream(self):
        candidate = {
            "status": "active",
            "availability": "hls",
            "source_kind": "linear_channel",
            "title": "Barcelona vs PSG — Esport3",
            "url": "https://directes-tv-int.3catdirectes.cat/live-content/esport3-hls/master.m3u8",
        }
        self.assertEqual(matching_stream_candidates(self.match, [candidate]), [])

    def test_watchfooty_matches_structured_teams_and_kickoff(self):
        candidate = {
            "provider": "watchfooty_api",
            "event_home": "Barcelona",
            "event_away": "PSG",
            "event_timestamp": "2026-12-04T20:05:00Z",
            "title": "Fixture metadata",
            "source_channel": "WatchFooty API",
        }
        match = dict(
            self.match,
            kickoff_utc="2026-12-04T20:00:00Z",
        )
        self.assertTrue(source_matches_event(candidate, match))

    def test_watchfooty_allows_reversed_home_away_order(self):
        candidate = {
            "provider": "watchfooty_api",
            "event_home": "Paris Saint-Germain",
            "event_away": "FC Barcelona",
            "event_timestamp": "2026-12-04T20:00:00Z",
        }
        match = dict(self.match, kickoff_utc="2026-12-04T20:00:00Z")
        self.assertTrue(source_matches_event(candidate, match))

    def test_watchfooty_rejects_wrong_opponent_even_if_title_claims_match(self):
        candidate = {
            "provider": "watchfooty_api",
            "event_home": "Barcelona",
            "event_away": "Chelsea",
            "event_timestamp": "2026-12-04T20:00:00Z",
            "title": "Barcelona vs PSG",
        }
        match = dict(self.match, kickoff_utc="2026-12-04T20:00:00Z")
        self.assertFalse(source_matches_event(candidate, match))

    def test_watchfooty_rejects_same_teams_on_different_kickoff(self):
        candidate = {
            "provider": "watchfooty_api",
            "event_home": "Barcelona",
            "event_away": "PSG",
            "event_timestamp": "2026-12-05T20:00:00Z",
        }
        match = dict(self.match, kickoff_utc="2026-12-04T20:00:00Z")
        self.assertFalse(source_matches_event(candidate, match))

    def test_watchfooty_requires_timestamps_for_fixture_association(self):
        candidate = {
            "provider": "watchfooty_api",
            "event_home": "Barcelona",
            "event_away": "PSG",
        }
        match = dict(self.match, kickoff_utc="2026-12-04T20:00:00Z")
        self.assertFalse(source_matches_event(candidate, match))

    def test_barcelona_filter_excludes_other_club_with_barcelona_in_its_name(self):
        self.assertTrue(team_name_matches_filter("FC Barcelona", "Barcelona"))
        self.assertTrue(team_name_matches_filter("Barça", "FC Barcelona"))
        self.assertFalse(team_name_matches_filter("Espanyol Barcelona", "Barcelona"))
        self.assertFalse(team_name_matches_filter("Barcelona B", "Barcelona"))


    def test_same_url_can_be_associate_to_two_fixtures(self):
        first = dict(self.match, kickoff_utc="2026-12-05T20:00:00Z")
        second = dict(self.match, kickoff_utc="2026-12-06T20:00:00Z")
        candidate = {
            "title": "Barcelona vs PSG — emisión",
            "url": "https://cdn.example/shared-feed.m3u8",
            "status": "pending",
            "source_scope": "shared",
        }
        expected = ["https://cdn.example/shared-feed.m3u8"]
        self.assertEqual([row["url"] for row in matching_unverified_candidates(first, [candidate])], expected)
        self.assertEqual([row["url"] for row in matching_unverified_candidates(second, [candidate])], expected)

    def test_same_url_is_deduplicated_within_one_fixture(self):
        candidates = [
            {"title": "Barcelona vs PSG — emisión A", "url": "https://cdn.example/shared.m3u8", "status": "pending"},
            {"title": "Barcelona vs PSG — emisión B", "url": "https://cdn.example/shared.m3u8", "status": "pending"},
        ]
        self.assertEqual(len(matching_unverified_candidates(self.match, candidates)), 1)

    def test_unassociated_candidates_are_separate_from_club_matches(self):
        candidates = [
            {"title": "Bundesliga — Feed 1", "url": "https://cdn.example/bundesliga.m3u8", "status": "pending"},
            {"title": "Barcelona vs PSG — Feed 1", "url": "https://cdn.example/barca-psg.m3u8", "status": "pending"},
        ]
        self.assertEqual(
            [row["url"] for row in candidates_without_event_match(candidates, [self.match])],
            ["https://cdn.example/bundesliga.m3u8"],
        )

    def test_unassociated_candidate_urls_are_preserved(self):
        candidate = {
            "title": "Bundesliga — Feed 1",
            "url": "https://cdn.example/bundesliga.m3u8",
            "status": "pending",
        }
        result = candidates_without_event_match([candidate], [self.match])
        self.assertEqual(result[0]["url"], "https://cdn.example/bundesliga.m3u8")

    def test_rejects_generic_sports_source(self):
        candidate = {"title": "Live football HD", "source_channel": "Sports TV"}
        self.assertFalse(source_matches_event(candidate, self.match))

    def test_rejects_source_that_names_only_one_opponent(self):
        candidate = {"title": "Barcelona live", "source_channel": "Football"}
        self.assertFalse(source_matches_event(candidate, self.match))


    def test_returns_all_active_verified_sources_for_a_match(self):
        candidates = [
            {"title": "Barcelona vs PSG HLS", "source_channel": "Sports",
             "url": "https://cdn.example/one.m3u8", "status": "active",
             "availability": "hls"},
            {"title": "Barcelona PSG direct", "source_channel": "Sports 2",
             "url": "https://cdn.example/two.mp4", "status": "active",
             "availability": "direct_stream"},
            {"title": "Barcelona only", "source_channel": "Sports",
             "url": "https://cdn.example/wrong.m3u8", "status": "active",
             "availability": "hls"},
            {"title": "Barcelona PSG pending", "source_channel": "Sports",
             "url": "https://cdn.example/pending.m3u8", "status": "pending",
             "availability": "hls"},
            {"title": "Barcelona PSG page", "source_channel": "Sports",
             "url": "https://cdn.example/watch", "status": "active",
             "availability": "web_platform"},
        ]
        result = matching_stream_candidates(self.match, candidates)
        self.assertEqual(
            [item["url"] for item in result],
            ["https://cdn.example/one.m3u8", "https://cdn.example/two.mp4"],
        )


    def test_broadcast_is_associated_only_when_both_teams_match(self):
        broadcast = {"home_team": "FC Barcelona", "away_team": "Paris Saint-Germain"}
        self.assertTrue(broadcast_matches_event(broadcast, self.match))
        wrong = {"home_team": "FC Barcelona", "away_team": "Chelsea"}
        self.assertFalse(broadcast_matches_event(wrong, self.match))

    def test_linear_channel_requires_both_schedules_live_and_matching_kickoff(self):
        broadcast = {
            "home_team": "FC Barcelona",
            "away_team": "Paris Saint-Germain",
            "state": "live",
            "kickoff_utc": "2026-12-04T20:00:00Z",
        }
        match = dict(self.match, state="in", kickoff_utc="2026-12-04T20:05:00Z")
        self.assertTrue(broadcast_stream_matches_event(broadcast, match))
        self.assertFalse(broadcast_stream_matches_event(dict(broadcast, state="prematch"), match))
        self.assertFalse(broadcast_stream_matches_event(broadcast, dict(match, state="pre")))
        self.assertFalse(broadcast_stream_matches_event(broadcast, dict(match, kickoff_utc="2026-12-05T20:05:00Z")))
        self.assertFalse(broadcast_stream_matches_event(dict(broadcast, kickoff_utc=""), match))

    def test_parser_exposes_local_date_and_time_for_today_view(self):
        payload = {
            "events": [{
                "id": "12345",
                "name": "Barcelona vs. PSG",
                "date": "2026-12-05T20:00:00Z",
                "status": {"type": {"state": "pre", "shortDetail": "Scheduled"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Paris Saint-Germain"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload, "Champions League")[0]
        self.assertRegex(event["kickoff_date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertRegex(event["kickoff_time"], r"^\d{2}:\d{2}$")
        self.assertTrue(event["kickoff_local"].endswith(event["kickoff_time"]))

    def test_today_filter_uses_the_local_kickoff_date(self):
        matches = [
            {"kickoff_date": "2026-12-05", "name": "Hoy"},
            {"kickoff_date": "2026-12-06", "name": "Mañana"},
        ]
        self.assertEqual(
            [match["name"] for match in matches_on_local_date(matches, "2026-12-05")],
            ["Hoy"],
        )
        self.assertEqual(matches_on_local_date(matches, "2026-12-07"), [])

    def test_live_match_started_before_midnight_stays_in_the_today_view(self):
        matches = [
            {"kickoff_date": "2026-12-04", "state": "in", "name": "En directo"},
            {"kickoff_date": "2026-12-04", "state": "post", "name": "Terminado"},
        ]
        self.assertEqual(
            [match["name"] for match in matches_on_local_date(matches, "2026-12-05")],
            ["En directo"],
        )

    def test_malformed_kickoff_date_does_not_break_the_agenda(self):
        payload = {
            "events": [{
                "id": "1",
                "name": "Barcelona vs. PSG",
                "date": "not-a-date",
                "status": {"type": {"state": "pre"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Paris Saint-Germain"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload)[0]
        self.assertEqual(event["kickoff_date"], "")
        self.assertEqual(event["kickoff_utc"], "not-a-date")

    def test_espanyol_barcelona_is_not_confused_with_fc_barcelona(self):
        match = {
            "home_team": "Espanyol Barcelona",
            "away_team": "Paris Saint-Germain",
            "teams": ["Espanyol Barcelona", "Paris Saint-Germain"],
        }
        candidate = {"title": "Barcelona vs PSG - live stream", "source_channel": "Football"}
        self.assertFalse(source_matches_event(candidate, match))

    def test_parser_keeps_event_identity_and_home_away_teams(self):
        payload = {
            "events": [{
                "id": "12345",
                "name": "Barcelona vs. PSG",
                "date": "2026-12-03T20:00:00Z",
                "status": {"type": {"state": "pre", "shortDetail": "Scheduled"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Paris Saint-Germain"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload, "Champions League")[0]
        self.assertEqual(event["id"], "12345")
        self.assertEqual(event["home_team"], "FC Barcelona")
        self.assertEqual(event["away_team"], "Paris Saint-Germain")
        self.assertEqual(event["teams"], ["FC Barcelona", "Paris Saint-Germain"])


if __name__ == "__main__":
    unittest.main()
