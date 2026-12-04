import json
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

BASE = "https://api.rtve.es"


def fetch_json(url):
    request = Request(
        url,
        headers={
            "User-Agent": "MatchFinder-Research/0.10.10",
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def redact(value, key=""):
    lowered = key.casefold()
    if any(part in lowered for part in ("url", "link", "stream", "manifest", "token", "media", "source")):
        return "[redacted]"
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in list(value.items())[:35]}
    if isinstance(value, list):
        return [redact(item, key) for item in value[:3]]
    if isinstance(value, str):
        return value[:180]
    return value


def page_items(payload):
    return ((payload or {}).get("page") or {}).get("items") or []


def summarize_feed(label, payload):
    items = page_items(payload)
    print(json.dumps({
        "feed": label,
        "top_keys": list((payload or {}).keys()),
        "page_keys": list(((payload or {}).get("page") or {}).keys()),
        "item_count_in_page": len(items),
        "sample_items": [redact(item) for item in items[:3]],
    }, ensure_ascii=False))


def main():
    catalog_url = BASE + "/api/cadenas.json?size=500&offset=0"
    catalog = fetch_json(catalog_url)
    channels = page_items(catalog)
    matches = [
        item for item in channels
        if "teledeporte" in str(item.get("title", "")).casefold()
        or "teledeporte" in str(item.get("uid", "")).casefold()
        or "tdp" == str(item.get("uid", "")).casefold()
    ]
    print(json.dumps({
        "probe": "RTVE public channel catalogue",
        "catalog_total": ((catalog.get("page") or {}).get("total")),
        "catalog_items": len(channels),
        "teledeporte_matches": [
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "uid": item.get("uid"),
                "directos_refs": {
                    key: ("present" if item.get(key) else "missing")
                    for key in (
                        "directosProximosRef",
                        "directosEnvivoProximosRef",
                        "directosTodosProximosRef",
                    )
                },
            }
            for item in matches
        ],
    }, ensure_ascii=False))

    for channel in matches:
        for field in (
            "directosProximosRef",
            "directosEnvivoProximosRef",
            "directosTodosProximosRef",
        ):
            ref = channel.get(field)
            if not ref:
                continue
            url = urljoin(BASE + "/", ref)
            if urlsplit(url).hostname not in ("api.rtve.es", "www.rtve.es"):
                print(json.dumps({"feed": field, "error": "unexpected host"}))
                continue
            try:
                summarize_feed(field, fetch_json(url))
            except Exception as exc:
                print(json.dumps({"feed": field, "error": str(exc)[:240]}))

    global_feed = BASE + "/api/lives/agr-directos/7/directos.json"
    try:
        summarize_feed("global_directos_collection", fetch_json(global_feed))
    except Exception as exc:
        print(json.dumps({"feed": "global_directos_collection", "error": str(exc)[:240]}))


if __name__ == "__main__":
    main()
