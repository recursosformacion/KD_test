# -*- coding: utf-8 -*-
"""Large, readable source diagnostics window for Kodi."""
import xbmcgui


_WindowXMLDialog = getattr(xbmcgui, "WindowXMLDialog", object)


class SourceDiagnosticsDialog(_WindowXMLDialog):
    """Render diagnostics in a full-screen Kodi XML dialog."""

    def __init__(self, xml_filename, script_path, default_skin="Default",
                 default_res="1080i", title="", body=""):
        # WindowXMLDialog's native constructor must receive these arguments.
        super(SourceDiagnosticsDialog, self).__init__(
            xml_filename, script_path, default_skin, default_res
        )
        self.title = title
        self.body = body

    def onInit(self):
        self.getControl(10).setLabel(self.title)
        self.getControl(11).setText(self.body)
        # Textbox is for reading only; focusing it caused Kodi focus warnings.
        self.setFocus(self.getControl(2))

    def onClick(self, control_id):
        if control_id == 2:
            self.close()

    def onAction(self, action):
        # Back/Escape closes the modal without exposing the previous window.
        action_id = getattr(action, "getId", lambda: -1)()
        if action_id in (9, 10):  # ACTION_PREVIOUS_MENU / ACTION_NAV_BACK
            self.close()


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
    try:
        dialog.doModal()
    finally:
        del dialog
