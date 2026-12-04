import os
import tempfile
import unittest

from resources.lib.research.repository import ResearchRepository, _normalise_domain


class ResearchRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = ResearchRepository(os.path.join(self.temp.name, "research.sqlite"))

    def tearDown(self):
        self.temp.cleanup()

    def test_domain_is_reduced_to_public_host(self):
        self.assertEqual(_normalise_domain("https://Example.org/path?q=1"), "example.org")

    def test_service_is_upserted_without_duplicates(self):
        first = self.repo.add_service("Servicio A", "https://example.org/catalog")
        second = self.repo.add_service("Servicio A actualizado", "example.org")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(len(self.repo.list_services()), 1)
        self.assertEqual(second["name"], "Servicio A actualizado")

    def test_media_playback_urls_are_rejected_as_public_evidence(self):
        with self.assertRaises(ValueError):
            self.repo.add_service(
                "Servicio", "example.org",
                public_reference="https://example.org/live/index.m3u8"
            )

    def test_observation_records_country_access_and_result(self):
        service = self.repo.add_service("Servicio", "example.org")
        observation_id = self.repo.record_observation(
            service["id"], "Barcelona - Celta", "FC Barcelona", "RC Celta",
            kickoff="2026-12-05T20:00:00Z", country="España",
            access_method="web", registration_required=True,
            playback_state="partial", duration_minutes=12,
            evidence_reference="https://example.org/about",
            notes="Prueba parcial documentada"
        )
        rows = self.repo.list_observations(service["id"])
        self.assertEqual(rows[0]["id"], observation_id)
        self.assertEqual(rows[0]["country"], "España")
        self.assertEqual(rows[0]["playback_state"], "partial")
        self.assertEqual(len(rows[0]["evidence_fingerprint"]), 64)

    def test_rejects_unknown_service_and_invalid_playback_state(self):
        with self.assertRaises(ValueError):
            self.repo.record_observation(999, "Partido")
        service = self.repo.add_service("Servicio", "example.org")
        with self.assertRaises(ValueError):
            self.repo.record_observation(service["id"], "Partido", playback_state="play_now")


if __name__ == "__main__":
    unittest.main()
