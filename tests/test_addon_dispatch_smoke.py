import importlib
import sys
import tempfile
import types
import unittest
from unittest.mock import patch


class AddonDispatchSmokeTests(unittest.TestCase):
    def test_addon_entrypoint_dispatches_menus_without_recursion(self):
        added_items = []
        ended = []

        fake_xbmc = types.ModuleType("xbmc")
        fake_xbmc.LOGINFO = 1
        fake_xbmc.LOGWARNING = 2
        fake_xbmc.LOGERROR = 3
        fake_xbmc.LOGDEBUG = 0
        fake_xbmc.log = lambda *a, **k: None
        fake_xbmc.getCondVisibility = lambda cond: False
        fake_xbmc.executebuiltin = lambda cmd: None

        class _FakeAddon:
            def getAddonInfo(self, key):
                return tempfile.gettempdir()

            def getSetting(self, key):
                return ""

        fake_xbmcaddon = types.ModuleType("xbmcaddon")
        fake_xbmcaddon.Addon = _FakeAddon

        class _FakeListItem:
            def __init__(self, label="", path=""):
                self.label = label
                self.path = path

            def setArt(self, art):
                pass

            def setProperty(self, k, v):
                pass

            def addContextMenuItems(self, items):
                pass

        class _FakeWindowDialog:
            pass

        fake_xbmcgui = types.ModuleType("xbmcgui")
        fake_xbmcgui.NOTIFICATION_INFO = "info"
        fake_xbmcgui.NOTIFICATION_WARNING = "warning"
        fake_xbmcgui.NOTIFICATION_ERROR = "error"
        fake_xbmcgui.ListItem = _FakeListItem
        fake_xbmcgui.WindowDialog = _FakeWindowDialog

        fake_xbmcplugin = types.ModuleType("xbmcplugin")
        fake_xbmcplugin.addDirectoryItem = lambda h, u, item, isFolder=False: added_items.append((item.label, u, isFolder))
        fake_xbmcplugin.endOfDirectory = lambda h, **k: ended.append(h)

        fake_xbmcvfs = types.ModuleType("xbmcvfs")
        fake_xbmcvfs.translatePath = lambda p: p

        stubs = {
            "xbmc": fake_xbmc,
            "xbmcaddon": fake_xbmcaddon,
            "xbmcgui": fake_xbmcgui,
            "xbmcplugin": fake_xbmcplugin,
            "xbmcvfs": fake_xbmcvfs,
        }
        with patch.dict(sys.modules, stubs), patch.object(sys, "argv", ["plugin://plugin.video.matchfinder/", "7", ""]):
            sys.modules.pop("addon", None)
            addon_mod = importlib.import_module("addon")
            addon_mod.run()
            self.assertEqual(ended, [7])
            self.assertTrue(any(label == "TV" for label, _, _ in added_items))
            self.assertTrue(any(label == "FÚTBOL" for label, _, _ in added_items))

            for handle, action in ((8, "?action=tv_menu"), (9, "?action=radio_menu"), (10, "?action=football_menu")):
                added_items.clear()
                ended.clear()
                with patch.object(sys, "argv", ["plugin://plugin.video.matchfinder/", str(handle), action]):
                    addon_mod.run()
                self.assertEqual(ended, [handle])
                self.assertGreaterEqual(len(added_items), 2)


if __name__ == "__main__":
    unittest.main()
