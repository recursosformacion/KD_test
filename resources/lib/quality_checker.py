# -*- coding: utf-8 -*-
"""Conservative HTTP/HLS availability checks; does not bypass access controls."""
import ipaddress
import re
import socket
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
    request_headers = {"User-Agent": "MatchFinder-Kodi/0.1", "Accept": "*/*"}
    if headers:
        request_headers.update(headers)
    request = Request(url, headers=request_headers, method=method)
    return build_opener(SafeRedirectHandler()).open(request, timeout=timeout)


def _hls_quality(body, base_url):
    lines = [line.strip() for line in body.decode("utf-8", "replace").splitlines()]
    variants = []
    pending_bandwidth = None
    for line in lines:
        if line.startswith("#EXT-X-STREAM-INF:"):
            match = re.search(r"(?:^|,)BANDWIDTH=(\d+)", line.split(":", 1)[1])
            pending_bandwidth = int(match.group(1)) if match else 0
        elif line and not line.startswith("#") and pending_bandwidth is not None:
            variants.append((pending_bandwidth, urljoin(base_url, line)))
            pending_bandwidth = None
    if variants:
        bandwidth, variant_url = max(variants, key=lambda value: value[0])
        return variant_url, "{} kbps".format(int(bandwidth / 1000))
    return base_url, "HLS"


def check_stream(url, timeout=10):
    result = {"ok": False, "url": url, "quality": "", "title": ""}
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
        result["url"], result["quality"] = _hls_quality(body, final_url)
        result["ok"] = True
        return result

    if content_type.startswith("video/") or content_type.startswith("audio/") or content_type == "application/octet-stream":
        result["quality"] = content_type or "HTTP multimedia"
        result["ok"] = True
        return result

    if content_type in ("text/html", "application/xhtml+xml"):
        result["error"] = "El servidor ha devuelto una página HTML, no un flujo multimedia."
    elif content_type:
        result["error"] = "Tipo de contenido no multimedia: {}".format(content_type)
    else:
        result["error"] = "El servidor no ha identificado el tipo de contenido."
    return result
