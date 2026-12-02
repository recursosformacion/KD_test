# -*- coding: utf-8 -*-
"""Pure-Python QR code PNG generator for displaying invite links in Kodi."""
import os
import sys

_VENDOR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
if os.path.isdir(_VENDOR_DIR) and _VENDOR_DIR not in sys.path:
    sys.path.insert(0, _VENDOR_DIR)

from resources.lib.utils import log


def generate_qr_png(text, output_path, scale=10, border=4):
    """Generate a high-contrast PNG QR code for `text` at `output_path`.

    Returns `output_path` on success, or None if the pure-Python `segno`
    library is unavailable or generation fails.
    """
    value = str(text or "").strip()
    if not value:
        return None
    try:
        import segno
    except ImportError:
        log("Librería segno no disponible para generar códigos QR.")
        return None

    try:
        parent = os.path.dirname(os.path.abspath(output_path))
        if parent and not os.path.isdir(parent):
            os.makedirs(parent)
        qr = segno.make(value, error="m")
        qr.save(output_path, kind="png", scale=scale, border=border, dark="#000000", light="#FFFFFF")
        return output_path
    except Exception as exc:
        log("No se pudo generar el código QR: {}".format(exc))
        return None
