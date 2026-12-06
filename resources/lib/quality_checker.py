# -*- coding: utf-8 -*-
"""Conservative HTTP/HLS availability checks, 5-state classification and scoring."""
import ipaddress
import re
import socket
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

WEB_PLATFORM_HOSTS = (
    "youtube.com", "youtu.be", "twitch.tv", "dailymotion.com", "vimeo.com",
    "rtve.es", "atresplayer.com", "mitele.es", "mediaset.es", "pluto.tv",
    "rakuten.tv", "facebook.com", "instagram.com", "x.com", "twitter.com",
    "tiktok.com", "kick.com",
)

NEWS_PRESS_HOSTS = (
    "mundodeportivo.com", "marca.com", "as.com", "sport.es", "euro-football.ru",
    "goal.com", "transfermarkt.com", "transfermarkt.es",
    "roobet.com", "rainbet.com", "brahma777.co",
)


class UnsafeTarget(Exception):
    pass


def is_web_platform_url(url):
    host = (urlsplit(url).hostname or "").lower()
    return any(host == domain or host.endswith("." + domain) for domain in WEB_PLATFORM_HOSTS)


def is_news_press_url(url):
    host = (urlsplit(url).hostname or "").lower()
    return any(host == domain or host.endswith("." + domain) for domain in NEWS_PRESS_HOSTS)


def _validate_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsafeTarget("Solo se admiten URLs HTTP/HTTPS.")
    host = parts.hostname.lower()
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise UnsafeTarget("Destino local no permitido.")
    try:
        addresses = {item[4][0] for item in socket.getaddrinfo(host, None)}
        for address in addresses:
            ip = ipaddress.ip_address(address.split("%")[0])
            if (ip.is_private or ip.is_loopback or ip.is_link_local or
                    ip.is_multicast or ip.is_reserved or ip.is_unspecified):
                raise UnsafeTarget("La URL resuelve a una dirección no pública.")
    except socket.gaierror:
        raise UnsafeTarget("No se pudo resolver el dominio.")
    return url


class SafeRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _request(url, timeout, method="GET", headers=None):
    _validate_url(url)
    request_headers = {"User-Agent": "MatchFinder-Kodi/0.8", "Accept": "*/*"}
    if headers:
        request_headers.update(headers)
    request = Request(url, headers=request_headers, method=method)
    return build_opener(SafeRedirectHandler()).open(request, timeout=timeout)


def _hls_quality(body, base_url):
    lines = [line.strip() for line in body.decode("utf-8", "replace").splitlines()]
    variants = []
    pending = None
    for line in lines:
        if line.startswith("#EXT-X-STREAM-INF:"):
            attrs = line.split(":", 1)[1]
            bw_match = re.search(r"(?:^|,)BANDWIDTH=(\d+)", attrs)
            res_match = re.search(r"(?:^|,)RESOLUTION=(\d+)x(\d+)", attrs)
            bandwidth = int(bw_match.group(1)) if bw_match else 0
            height = int(res_match.group(2)) if res_match else 0
            pending = (height, bandwidth)
        elif line and not line.startswith("#") and pending is not None:
            height, bandwidth = pending
            variants.append((height, bandwidth, urljoin(base_url, line)))
            pending = None
    if variants:
        height, bandwidth, variant_url = max(variants, key=lambda v: (v[0], v[1]))
        bitrate_kbps = int(bandwidth / 1000) if bandwidth else 0
        parts = []
        if height:
            parts.append("{}p".format(height))
        if bitrate_kbps:
            parts.append("{} kbps".format(bitrate_kbps))
        label = " · ".join(parts) if parts else "HLS"
        return variant_url, label, height, bitrate_kbps
    return base_url, "HLS", 0, 0


def compute_quality_score(result, channel_reliability=None):
    """Compute a 0-100 ranking score from resolution, bitrate, latency and history."""
    height = int(result.get("height") or 0)
    bitrate_kbps = int(result.get("bitrate_kbps") or 0)
    latency_ms = int(result.get("latency_ms") or 0)
    is_hls = bool(result.get("is_hls"))

    if height >= 1080 or bitrate_kbps >= 4500:
        media_score = 60
    elif height >= 720 or bitrate_kbps >= 2200:
        media_score = 48
    elif height >= 480 or bitrate_kbps >= 1000:
        media_score = 35
    elif bitrate_kbps > 0:
        media_score = 28
    elif is_hls:
        media_score = 25
    else:
        media_score = 20

    if latency_ms <= 0:
        latency_score = 10
    elif latency_ms <= 350:
        latency_score = 20
    elif latency_ms <= 900:
        latency_score = 15
    elif latency_ms <= 2000:
        latency_score = 10
    else:
        latency_score = 5

    if channel_reliability is None:
        reliability_score = 10
    else:
        reliability_score = int(round(max(0.0, min(1.0, float(channel_reliability))) * 20))

    return min(100, media_score + latency_score + reliability_score)


def _classify_error(exc, url):
    if isinstance(exc, UnsafeTarget):
        return "invalid_html"
    if isinstance(exc, HTTPError):
        if exc.code == 429:
            return "rate_limited"
        if exc.code in (400, 404, 410):
            return "web_platform" if is_web_platform_url(url) else "invalid_html"
        return "unavailable"
    return "unavailable"


def check_stream(url, timeout=10, headers=None):
    """Check URL playability and classify into one of 5 availability states:
      - 'hls': valid HLS manifest
      - 'direct_stream': direct playable media stream
      - 'web_platform': official web platform without direct stream
      - 'rate_limited': the server answered HTTP 429
      - 'unavailable': temporarily unreachable / server error
      - 'invalid_html': invalid URL, unsafe target, or HTML page
    """
    started = time.monotonic()
    result = {
        "ok": False,
        "availability": "unavailable",
        "url": url,
        "quality": "",
        "title": "",
        "height": 0,
        "bitrate_kbps": 0,
        "latency_ms": 0,
        "is_hls": False,
        "score": 0,
    }
    if is_news_press_url(url):
        result["availability"] = "invalid_html"
        result["error"] = "Dominio de prensa/noticias deportivas descartado."
        return result
    # Playback checks must be bounded and must not retry a slow HEAD with a
    # second full GET. Some IPTV origins do not implement HEAD and can consume
    # two complete timeouts for every user selection. A single ranged GET both
    # identifies media content and retrieves the HLS manifest when applicable.
    response = None
    try:
        request_timeout = min(max(float(timeout or 6), 1.0), 6.0)
        request_headers = dict(headers or {})
        request_headers["Range"] = "bytes=0-65535"
        response = _request(url, request_timeout, "GET", request_headers)
        status = getattr(response, "status", 200)
        final_url = response.geturl()
        content_type = response.headers.get("Content-Type", "").lower().split(";", 1)[0].strip()
        if status >= 400:
            raise HTTPError(final_url, status, "HTTP {}".format(status), None, None)
        hls_hint = (".m3u8" in urlsplit(final_url).path.lower() or
                    "mpegurl" in content_type or content_type in ("", "text/plain"))
        body = response.read(65536) if hls_hint else b""
        response.close()
        response = None
    except Exception as exc:
        if response is not None:
            try:
                response.close()
            except Exception:
                pass
        result["availability"] = _classify_error(exc, url)
        if isinstance(exc, HTTPError) and exc.code == 429:
            result["error"] = "Demasiadas peticiones (HTTP 429). El servidor pide esperar."
            try:
                retry_after = (exc.headers or {}).get("Retry-After", "")
            except AttributeError:
                retry_after = ""
            if retry_after:
                result["error"] += " Reintenta en {} s.".format(retry_after)
        else:
            result["error"] = str(exc)
        return result

    result["url"] = final_url
    result["latency_ms"] = int((time.monotonic() - started) * 1000)
    is_hls = (".m3u8" in urlsplit(final_url).path.lower() or
              "mpegurl" in content_type or body.lstrip().startswith(b"#EXTM3U"))
    if is_hls:
        if not body:
            try:
                response = _request(final_url, timeout, "GET", {"Range": "bytes=0-65535"})
                body = response.read(65536)
                final_url = response.geturl()
                response.close()
            except Exception as exc:
                result["availability"] = _classify_error(exc, final_url)
                result["error"] = str(exc)
                return result
        if not body.lstrip().startswith(b"#EXTM3U"):
            result["availability"] = "web_platform" if is_web_platform_url(final_url) else "invalid_html"
            result["error"] = "La respuesta no parece un manifiesto HLS."
            return result
        variant_url, label, height, bitrate_kbps = _hls_quality(body, final_url)
        result["url"] = variant_url
        result["quality"] = label
        result["height"] = height
        result["bitrate_kbps"] = bitrate_kbps
        result["is_hls"] = True
        result["availability"] = "hls"
        result["ok"] = True
        result["score"] = compute_quality_score(result)
        return result

    if (
        content_type.startswith("video/")
        or content_type.startswith("audio/")
        or content_type in ("application/octet-stream", "application/dash+xml")
    ):
        result["quality"] = content_type or "HTTP multimedia"
        result["availability"] = "direct_stream"
        result["ok"] = True
        result["score"] = compute_quality_score(result)
        return result

    if is_web_platform_url(final_url):
        result["availability"] = "web_platform"
        result["error"] = "Plataforma web oficial sin flujo multimedia directo."
    elif content_type in ("text/html", "application/xhtml+xml"):
        result["availability"] = "invalid_html"
        result["error"] = "El servidor ha devuelto una página HTML, no un flujo multimedia."
    elif content_type:
        result["availability"] = "invalid_html"
        result["error"] = "Tipo de contenido no multimedia: {}".format(content_type)
    else:
        result["availability"] = "invalid_html"
        result["error"] = "El servidor no ha identificado el tipo de contenido."
    return result
