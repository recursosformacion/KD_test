# -*- coding: utf-8 -*-
try:
    import xbmc
except ImportError:  # pragma: no cover - outside Kodi (unit tests)
    xbmc = None

LOGINFO = getattr(xbmc, "LOGINFO", 1)


def log(message, level=LOGINFO):
    if xbmc is not None:
        xbmc.log("[plugin.video.matchfinder] {}".format(message), level)
