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

    def test_all_internal_imports_resolve(self):
        import ast
        import pathlib

        stubs = {}
        for mod_name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcplugin", "xbmcvfs"):
            m = types.ModuleType(mod_name)
            m.LOGINFO = 1
            m.LOGWARNING = 2
            m.LOGERROR = 3
            m.LOGDEBUG = 0
            m.NOTIFICATION_INFO = "i"
            m.NOTIFICATION_WARNING = "w"
            m.NOTIFICATION_ERROR = "e"
            m.WindowDialog = object
            m.Addon = object
            m.translatePath = lambda p: p
            stubs[mod_name] = m

        broken = []
        with patch.dict(sys.modules, stubs):
            files = [pathlib.Path("addon.py"), pathlib.Path("service.py")] + sorted(
                pathlib.Path("resources").rglob("*.py")
            )
            for path in files:
                if "vendor" in path.parts:
                    continue
                tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"), filename=str(path))
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("resources."):
                        mod = importlib.import_module(node.module)
                        for alias in node.names:
                            if alias.name == "*":
                                continue
                            if hasattr(mod, alias.name):
                                continue
                            try:
                                importlib.import_module("{}.{}".format(node.module, alias.name))
                            except ImportError:
                                broken.append("{}:{} -> {}.{}".format(path, node.lineno, node.module, alias.name))
        self.assertEqual(broken, [])

    def test_source_diagnostics_dialog_passes_xml_args_to_new(self):
        captured = {}

        class _FakeWindowXMLDialog:
            def __new__(cls, xml_filename, script_path, default_skin="Default", default_res="720p", **kwargs):
                captured["new_args"] = (xml_filename, script_path, default_skin, default_res)
                return super().__new__(cls)

            def doModal(self):
                captured["modal"] = True

        fake_xbmcgui = types.ModuleType("xbmcgui")
        fake_xbmcgui.WindowXMLDialog = _FakeWindowXMLDialog
        with patch.dict(sys.modules, {"xbmcgui": fake_xbmcgui}):
            sys.modules.pop("resources.lib.source_diagnostics_dialog", None)
            mod = importlib.import_module("resources.lib.source_diagnostics_dialog")
            mod.show_source_diagnostics("/path/to/addon", "Titulo", "Cuerpo")
        self.assertEqual(
            captured["new_args"],
            ("SourceDiagnostics.xml", "/path/to/addon", "Default", "1080i"),
        )
        self.assertTrue(captured.get("modal"))


if __name__ == "__main__":
    unittest.main()
