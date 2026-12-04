# -*- coding: utf-8 -*-
"""Small Kodi-side client for a user-configured EasyProxy instance."""
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class EasyProxyError(Exception):
    """Raised when EasyProxy cannot resolve a candidate URL."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _validate_http_url(value, label):
    parsed = urlsplit(str(value or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise EasyProxyError("{} no es una URL HTTP(S) válida.".format(label))
    if parsed.username or parsed.password:
        raise EasyProxyError("{} no puede incluir credenciales en la URL.".format(label))
    return parsed


def build_extractor_url(base_url, source_url, api_password=""):
    """Build the documented EasyProxy extractor URL without touching source headers."""
    base = _validate_http_url(base_url, "El servidor EasyProxy")
    _validate_http_url(source_url, "La fuente candidata")
    try:
        from resources.lib.quality_checker import _validate_url, UnsafeTarget
        _validate_url(source_url)
    except UnsafeTarget as exc:
        raise EasyProxyError("Fuente candidata rechazada por seguridad: {}".format(exc))
    root = "{}://{}".format(base.scheme, base.netloc)
    query = {"url": source_url, "redirect_stream": "true"}
    if api_password:
        query["api_password"] = api_password
    return root + "/extractor/video?" + urlencode(query)


def resolve_video_url(base_url, source_url, timeout=10, api_password=""):
    """Ask EasyProxy to resolve a candidate and return its redirect target.

    EasyProxy's documented redirect mode returns a 302 to a playback URL
    served by the proxy. We deliberately do not follow the redirect here:
    Kodi must receive the final URL, not the extractor response body.
    """
    endpoint = build_extractor_url(base_url, source_url, api_password)
    request = Request(endpoint, headers={
        "Accept": "application/json, */*",
        "User-Agent": "MatchFinder-Kodi/1.0",
    })
    opener = build_opener(_NoRedirect())
    try:
        response = opener.open(request, timeout=max(3, int(timeout or 10)))
    except HTTPError as exc:
        if exc.code in (301, 302, 303, 307, 308):
            location = exc.headers.get("Location")
            if not location:
                raise EasyProxyError("EasyProxy respondió con una redirección sin destino.")
            target = urljoin(endpoint, location)
            parsed_target = _validate_http_url(target, "El destino devuelto por EasyProxy")
            base = _validate_http_url(base_url, "El servidor EasyProxy")
            if parsed_target.hostname != base.hostname or parsed_target.port != base.port:
                raise EasyProxyError("La redirección no pertenece al servidor EasyProxy configurado.")
            return target
        detail = exc.read(2048).decode("utf-8", "replace")
        raise EasyProxyError("EasyProxy respondió HTTP {}: {}".format(exc.code, detail[:300]))
    except (URLError, OSError) as exc:
        raise EasyProxyError("No se puede conectar con EasyProxy: {}".format(exc))

    try:
        status = getattr(response, "status", 200)
        body = response.read(65536).decode("utf-8", "replace")
    finally:
        response.close()
    if status < 200 or status >= 300:
        raise EasyProxyError("EasyProxy respondió HTTP {}.".format(status))
    try:
        payload = json.loads(body)
    except Exception:
        raise EasyProxyError("EasyProxy no devolvió una redirección ni una respuesta JSON válida.")
    target = payload.get("destination_url") or payload.get("url") or payload.get("proxy_url")
    if not target:
        raise EasyProxyError(payload.get("error") or payload.get("message") or "EasyProxy no encontró una dirección reproducible.")
    _validate_http_url(target, "La dirección devuelta por EasyProxy")
    return target

def check_resolved_stream(base_url, target_url, timeout=10):
    """Check that the configured EasyProxy instance serves an HLS manifest."""
    base = _validate_http_url(base_url, "El servidor EasyProxy")
    target = _validate_http_url(target_url, "La reproducción resuelta")
    if target.hostname != base.hostname or target.port != base.port:
        raise EasyProxyError("La dirección de reproducción no pertenece al EasyProxy configurado.")
    request = Request(target_url, headers={
        "Accept": "application/vnd.apple.mpegurl, application/x-mpegURL, */*",
        "Range": "bytes=0-65535",
        "User-Agent": "MatchFinder-Kodi/1.0",
    })
    try:
        response = build_opener(_NoRedirect()).open(request, timeout=max(3, int(timeout or 10)))
    except (HTTPError, URLError, OSError) as exc:
        raise EasyProxyError("EasyProxy no entrega el manifiesto: {}".format(exc))
    try:
        final_url = response.geturl()
        final = _validate_http_url(final_url, "La respuesta de EasyProxy")
        if final.hostname != base.hostname or final.port != base.port:
            raise EasyProxyError("EasyProxy redirigió fuera del servidor configurado.")
        content_type = response.headers.get("Content-Type", "").lower().split(";", 1)[0].strip()
        body = response.read(65536)
    finally:
        response.close()
    if not (body.lstrip().startswith(b"#EXTM3U") or
            content_type in ("application/vnd.apple.mpegurl", "application/x-mpegurl", "audio/mpegurl")):
        raise EasyProxyError("La respuesta de EasyProxy no es una lista HLS reproducible.")
    return {"ok": True, "availability": "hls", "url": target_url}
