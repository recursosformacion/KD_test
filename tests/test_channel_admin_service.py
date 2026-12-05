# -*- coding: utf-8 -*-
import unittest

from resources.lib.channel_admin_service import (
    channel_management_label,
    channel_management_options,
    group_channels_for_management,
)


class ChannelAdminServiceTests(unittest.TestCase):
    def test_groups_preserve_existing_admin_classification(self):
        channels = [
            {"identifier": "a", "category": "FUTBOL", "source_type": "iptv"},
            {"identifier": "b", "category": "OTRAS", "source_type": "telegram"},
            {"identifier": "c", "category": "TDT", "source_type": "iptv"},
            {"identifier": "d", "category": "RADIOS", "source_type": "iptv"},
            {"identifier": "e", "category": "OTRAS", "source_type": "iptv"},
            {"identifier": "f", "category": "OTRAS", "source_type": "manual"},
        ]
        groups = group_channels_for_management(channels)
        self.assertEqual([x["identifier"] for x in groups["football_telegram"]], ["a", "b", "f"])
        self.assertEqual([x["identifier"] for x in groups["tdt"]], ["c"])
        self.assertEqual([x["identifier"] for x in groups["radio"]], ["d"])
        self.assertEqual([x["identifier"] for x in groups["other"]], ["e"])

    def test_empty_input_returns_empty_groups(self):
        self.assertTrue(all(not values for values in group_channels_for_management(None).values()))

    def test_management_label_includes_status_subscribers_and_rate(self):
        label = channel_management_label({
            "display_name": "Canal Uno", "status": "active",
            "subscribers": 12000, "validity_rate": 0.875,
        })
        self.assertEqual(label, "Canal Uno [Activo] · 12000 suscr. — 88% válidos")

    def test_management_label_handles_missing_optional_values(self):
        self.assertEqual(
            channel_management_label({"identifier": "@canal", "status": "new"}),
            "@canal [Desconocido]",
        )

    def test_pending_channel_has_verify_action_first(self):
        self.assertEqual(channel_management_options({
            "status": "pending", "is_favorite": False,
        })[0], "Verificar ahora")

    def test_active_channel_does_not_get_verify_action(self):
        options = channel_management_options({"status": "active", "is_favorite": True})
        self.assertEqual(options[0], "Quitar de favoritos")
        self.assertEqual(options[-1], "Volver")


if __name__ == "__main__":
    unittest.main()
