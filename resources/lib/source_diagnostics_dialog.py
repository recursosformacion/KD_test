# -*- coding: utf-8 -*-
"""Display diagnostics through Kodi's native, modal text viewer.

Using Dialog.textviewer avoids custom WindowXMLDialog geometry and focus issues:
Kodi owns the full-screen modal surface, background dimming and scrolling.
"""


def show_source_diagnostics(addon_path, title, body):
    """Open a native full-screen, scrollable diagnostics viewer."""
    import xbmcgui

    # Native textviewer is modal: the directory underneath is not painted over
    # by our text and remains inaccessible until the user closes the viewer.
    xbmcgui.Dialog().textviewer(title, body, usemono=False)
