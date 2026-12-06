# -*- coding: utf-8 -*-
"""Large, readable source diagnostics window for Kodi."""
import xbmcgui


class SourceDiagnosticsDialog(xbmcgui.WindowXMLDialog):
    """Render diagnostics in a wide textbox with a smaller skin font."""

    def __init__(self, title, body):
        super(SourceDiagnosticsDialog, self).__init__(
            "SourceDiagnostics.xml",
            "",
            "Default",
            "1080i",
        )
        self.title = title
        self.body = body

    def onInit(self):
        self.getControl(10).setLabel(self.title)
        self.getControl(11).setText(self.body)


def show_source_diagnostics(title, body):
    """Open the custom full-screen diagnostics dialog."""
    dialog = SourceDiagnosticsDialog(title, body)
    dialog.doModal()
    del dialog
