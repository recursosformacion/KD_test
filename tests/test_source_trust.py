# -*- coding: utf-8 -*-
import unittest

from resources.lib.source_trust import (
    STATUS_INDEPENDENT, STATUS_OFFICIAL, STATUS_UNAUTHORIZED,
    STATUS_UNVERIFIED, RIGHTS_AUTHORIZED, RIGHTS_UNAUTHORIZED,
    RIGHTS_UNKNOWN, classify_broadcast, classify_provider,
)


class ProviderTrustTests(unittest.TestCase):
    def test_rights_holder_authorization_marks_scope_official(self):
        result = classify_provider([{"kind": "rights_holder_authorization",
            "url": "https://rights.example/notice", "jurisdiction": "ES",
            "scope": "competition season"}])
        self.assertEqual(result["provider_status"], STATUS_OFFICIAL)
        self.assertEqual(result["rights_status"], RIGHTS_AUTHORIZED)

    def test_explicit_rights_holder_finding_marks_unauthorized(self):
        result = classify_provider([{"kind": "rights_holder_unauthorized_notice",
            "url": "https://league.example/notice", "observed_at": "2026-12-06",
            "scope": "named service"}])
        self.assertEqual(result["provider_status"], STATUS_UNAUTHORIZED)
        self.assertEqual(result["rights_status"], RIGHTS_UNAUTHORIZED)

    def test_independent_disclaimer_does_not_prove_piracy(self):
        result = classify_provider([{"kind": "provider_disclaimer",
            "url": "https://provider.example/disclaimer",
            "statement": "not affiliated; embeds third-party content"}])
        self.assertEqual(result["provider_status"], STATUS_INDEPENDENT)
        self.assertEqual(result["rights_status"], RIGHTS_UNKNOWN)

    def test_unknown_provider_is_not_assumed_official_or_unauthorized(self):
        result = classify_provider([])
        self.assertEqual(result["provider_status"], STATUS_UNVERIFIED)
        self.assertEqual(result["rights_status"], RIGHTS_UNKNOWN)

    def test_event_specific_evidence_overrides_provider_profile(self):
        provider = [{"kind": "provider_disclaimer", "url": "https://x.example"}]
        event = [{"kind": "rights_holder_authorization",
                  "url": "https://rights.example/event", "scope": "this event in ES"}]
        result = classify_broadcast(provider, event)
        self.assertEqual(result["rights_status"], RIGHTS_AUTHORIZED)
        self.assertEqual(result["basis"], "event")

    def test_provider_evidence_is_fallback_not_blanket_illegality(self):
        result = classify_broadcast(
            [{"kind": "provider_disclaimer", "url": "https://x.example"}], [])
        self.assertEqual(result["rights_status"], RIGHTS_UNKNOWN)
        self.assertEqual(result["basis"], "provider")


if __name__ == "__main__":
    unittest.main()
