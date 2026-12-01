# -*- coding: utf-8 -*-
"""Conservative HTTP/HLS availability checks and quality scoring."""
import ipaddress
import re
import socket
import time
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError


class UnsafeTarget(Exception):
    pass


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
    request_headers = {"User-Agent": "MatchFinder-Kodi/0.4", "Accept": "*/*"}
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

    # Resolution / bitrate component (0-60)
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

    # Response latency component (0-20)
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

    # Channel historical reliability component (0-20)
    if channel_reliability is None:
        reliability_score = 10
    else:
        reliability_score = int(round(max(0.0, min(1.0, float(channel_reliability))) * 20))

    return min(100, media_score + latency_score + reliability_score)


def check_stream(url, timeout=10):
    started = time.monotonic()
    result = {
        "ok": False,
        "url": url,
        "quality": "",
        "title": "",
        "height": 0,
        "bitrate_kbps": 0,
        "latency_ms": 0,
        "is_hls": False,
        "score": 0,
    }
    try:
        response = _request(url, timeout, "HEAD")
        status = getattr(response, "status", 200)
        final_url = response.geturl()
        content_type = response.headers.get("Content-Type", "").lower().split(";", 1)[0].strip()
        response.close()
        if status >= 400:
            raise URLError("HTTP {}".format(status))
        hls_hint = (".m3u8" in urlsplit(final_url).path.lower() or
                    "mpegurl" in content_type)
        body = b""
        # Text/plain and unknown types may be HLS manifests; inspect a small prefix.
        if hls_hint or content_type in ("", "text/plain"):
            response = _request(final_url, timeout, "GET", {"Range": "bytes=0-65535"})
            status = getattr(response, "status", 200)
            final_url = response.geturl()
            content_type = response.headers.get("Content-Type", content_type).lower().split(";", 1)[0].strip()
            body = response.read(65536)
            response.close()
            if status >= 400:
                raise URLError("HTTP {}".format(status))
    except Exception:
        try:
            response = _request(url, timeout, "GET", {"Range": "bytes=0-65535"})
            status = getattr(response, "status", 200)
            final_url = response.geturl()
            content_type = response.headers.get("Content-Type", "").lower().split(";", 1)[0].strip()
            body = response.read(65536)
            response.close()
            if status >= 400:
                raise URLError("HTTP {}".format(status))
        except Exception as exc:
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
                result["error"] = str(exc)
                return result
        if not body.lstrip().startswith(b"#EXTM3U"):
            result["error"] = "La respuesta no parece un manifiesto HLS."
            return result
        variant_url, label, height, bitrate_kbps = _hls_quality(body, final_url)
        result["url"] = variant_url
        result["quality"] = label
        result["height"] = height
        result["bitrate_kbps"] = bitrate_kbps
        result["is_hls"] = True
        result["ok"] = True
        result["score"] = compute_quality_score(result)
        return result

    if content_type.startswith("video/") or content_type.startswith("audio/") or content_type == "application/octet-stream":
        result["quality"] = content_type or "HTTP multimedia"
        result["ok"] = True
        result["score"] = compute_quality_score(result)
        return result

    if content_type in ("text/html", "application/xhtml+xml"):
        result["error"] = "El servidor ha devuelto una página HTML, no un flujo multimedia."
    elif content_type:
        result["error"] = "Tipo de contenido no multimedia: {}".format(content_type)
    else:
        result["error"] = "El servidor no ha identificado el tipo de contenido."
    return result
