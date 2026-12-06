# -*- coding: utf-8 -*-
"""Large, readable source diagnostics window for Kodi."""
import xbmcgui


_WindowXMLDialog = getattr(xbmcgui, "WindowXMLDialog", object)


class SourceDiagnosticsDialog(_WindowXMLDialog):
    """Render diagnostics in a wide textbox with a smaller skin font."""

    def __init__(self, addon_path, title, body):
        super(SourceDiagnosticsDialog, self).__init__(
            "SourceDiagnostics.xml",
            addon_path,
            "Default",
            "1080i",
        )
        self.title = title
        self.body = body

    def onInit(self):
        self.getControl(10).setLabel(self.title)
        self.getControl(11).setText(self.body)


def show_source_diagnostics(addon_path, title, body):
    """Open the custom full-screen diagnostics dialog."""
    dialog = SourceDiagnosticsDialog(addon_path, title, body)
    dialog.doModal()
    del dialog
