# -*- coding: utf-8 -*-
import xbmc


def log(message, level=xbmc.LOGINFO):
    xbmc.log("[plugin.video.matchfinder] {}".format(message), level)
