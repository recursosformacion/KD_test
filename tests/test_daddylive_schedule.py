import unittest

from resources.lib.daddylive_schedule import parse_daddylive_schedule


class DaddyLiveScheduleTests(unittest.TestCase):
    def test_extracts_event_and_channel_labels_without_link_destinations(self):
        html = """
        <h2>Saturday 05th Dec 2026 - Schedule Time UK GMT</h2>
        <div>12:30 ⚽ England Championship : Middlesbrough 🏴 vs Derby County 🏴</div>
        <div><a href="https://example.invalid/player">Sky Sport+</a></div>
        <div><a href="https://example.invalid/embed">Event SD Stream</a></div>
        <div>15:00 ⚽ England Championship : Cardiff City vs Lincoln City</div>
        <div><a href="https://example.invalid/player2">Sky Sport+</a></div>
        """
        rows = parse_daddylive_schedule(
            html, observed_at="2026-12-05T08:00:00+00:00"
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["home_team"], "Middlesbrough 🏴")
        self.assertEqual(rows[0]["away_team"], "Derby County 🏴")
        self.assertEqual(rows[0]["channels"], ["Sky Sport+"])
        self.assertEqual(rows[0]["provider_status"], "independent")
        self.assertEqual(rows[0]["rights_status"], "unknown")
        self.assertEqual(rows[0]["observed_at"], "2026-12-05T08:00:00+00:00")
        self.assertNotIn("url", rows[0])
        self.assertNotIn("match_url", rows[0])


    def test_uses_each_day_header_for_its_own_fixtures(self):
        html = """
        <h2>Saturday 05th Dec 2026 - Schedule Time UK GMT</h2>
        <div>12:30 ⚽ League : Home A vs Away A</div>
        <a href="/channel">Channel A</a>
        <h2>Sunday 06th Dec 2026 - Schedule Time UK GMT</h2>
        <div>14:00 ⚽ League : Home B vs Away B</div>
        <a href="/channel2">Channel B</a>
        """
        rows = parse_daddylive_schedule(html)
        self.assertEqual(
            [row["kickoff_utc"] for row in rows],
            ["2026-12-05T12:30:00Z", "2026-12-06T14:00:00Z"],
        )

    def test_ignores_page_without_recognizable_schedule_date(self):
        rows = parse_daddylive_schedule(
            "<div>12:30 ⚽ League : Home vs Away</div>"
        )
        self.assertEqual(rows, [])

    def test_empty_channel_lists_are_not_reported(self):
        html = """
        <h2>Saturday 05th Dec 2026 - Schedule Time UK GMT</h2>
        <div>12:30 ⚽ League : Home vs Away</div>
        """
        self.assertEqual(parse_daddylive_schedule(html), [])


if __name__ == "__main__":
    unittest.main()
