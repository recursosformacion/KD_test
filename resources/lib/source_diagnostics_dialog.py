# -*- coding: utf-8 -*-
"""Large, readable source diagnostics window for Kodi."""
import xbmcgui


_WindowXMLDialog = getattr(xbmcgui, "WindowXMLDialog", object)


class SourceDiagnosticsDialog(_WindowXMLDialog):
    """Render diagnostics in a wide textbox with a smaller skin font.

    Kodi's C++ WindowXMLDialog.__new__ reads (xmlFilename, scriptPath,
    defaultSkin, defaultRes) before __init__ runs, so those positional
    arguments must be passed directly at construction time.
    """

    def __init__(self, xml_filename, script_path, default_skin="Default", default_res="1080i", title="", body=""):
        self.title = title
        self.body = body

    def onInit(self):
        self.getControl(10).setLabel(self.title)
        self.getControl(11).setText(self.body)


def show_source_diagnostics(addon_path, title, body):
    """Open the custom full-screen diagnostics dialog."""
    dialog = SourceDiagnosticsDialog(
        "SourceDiagnostics.xml",
        addon_path,
        "Default",
        "1080i",
        title=title,
        body=body,
    )
    dialog.doModal()
    del dialog
