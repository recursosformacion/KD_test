# -*- coding: utf-8 -*-
import os
import tempfile


def _clean(value):
    return str(value or "").replace("\r", " ").replace("\n", " ").strip()


def write_m3u(path, entries):
    directory = os.path.dirname(path) or "."
    if not os.path.isdir(directory):
        os.makedirs(directory)
    fd, temporary = tempfile.mkstemp(prefix="matchfinder-", suffix=".m3u",
                                     dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write("#EXTM3U\n")
            for entry in entries:
                title = _clean(entry.get("title")) or "Fuente de vídeo"
                quality = _clean(entry.get("quality"))
                if quality:
                    title = "{} [{}]".format(title, quality)
                stream.write('#EXTINF:-1,{}\n'.format(title))
                stream.write(_clean(entry.get("url")) + "\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return path
