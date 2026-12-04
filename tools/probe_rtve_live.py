import json
from urllib.request import Request, urlopen

URLS = [
    "https://api.rtve.es/api/lives/agr-directos/7/directos.json",
    "https://api2.rtve.es/api/lives/peticiones/28.json",
    "https://api.rtve.es/api/lives/peticiones/28.json",
    "https://www.rtve.es/api/lives/agr-directos/7/directos.json",
]
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.rtve.es/play/teledeporte/",
    "Origin": "https://www.rtve.es",
}
for url in URLS:
    try:
        req = Request(url, headers=HEADERS)
        with urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
        page = payload.get("page") or {}
        items = page.get("items") or []
        print(json.dumps({
            "url": url,
            "status": "ok",
            "top_keys": list(payload.keys()),
            "page_keys": list(page.keys()),
            "count": len(items),
            "sample": [
                {k: ("[redacted]" if any(x in k.casefold() for x in ("url","link","stream","media","token")) else str(v)[:120])
                 for k, v in item.items() if not isinstance(v, (dict,list))}
                for item in items[:3]
            ],
        }, ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({"url": url, "error": str(exc)[:200]}, ensure_ascii=False))
