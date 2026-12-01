# -*- coding: utf-8 -*-
import os
import tempfile


def _clean(value):
    return str(value or "").replace("\r", " ").replace("\n", " ").strip()


def _clean_attr(value):
    return _clean(value).replace('"', "'")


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
                rank = entry.get("rank")
                if rank is not None:
                    title = "#{} {}".format(rank, title)
                quality = _clean(entry.get("quality"))
                if quality:
                    title = "{} [{}]".format(title, quality)
                attr_parts = []
                tvg_id = _clean_attr(entry.get("tvg_id"))
                if tvg_id:
                    attr_parts.append('tvg-id="{}"'.format(tvg_id))
                tvg_logo = _clean_attr(entry.get("tvg_logo"))
                if tvg_logo:
                    attr_parts.append('tvg-logo="{}"'.format(tvg_logo))
                if entry.get("is_radio"):
                    attr_parts.append('radio="true"')
                group = _clean_attr(entry.get("group"))
                if group:
                    attr_parts.append('group-title="{}"'.format(group))
                attrs = (" " + " ".join(attr_parts)) if attr_parts else ""
                stream.write('#EXTINF:-1{},{}\n'.format(attrs, title))
                stream.write(_clean(entry.get("url")) + "\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return path
