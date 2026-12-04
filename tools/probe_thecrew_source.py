import io
import json
import re
import tokenize
import urllib.request
import zipfile

PACKAGES = {
    "plugin.video.thecrew_3.2.2": "https://raw.githubusercontent.com/thecrewwh/zips/master/matrix/_zip/plugin.video.thecrew/plugin.video.thecrew-3.2.2.zip",
    "script.module.thecrew_3.2.29": "https://raw.githubusercontent.com/thecrewwh/zips/master/matrix/_zip/script.module.thecrew/script.module.thecrew-3.2.29.zip",
}


def fetch_zip(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "MatchFinder-Research/0.10.10", "Accept": "application/zip,*/*"},
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        return zipfile.ZipFile(io.BytesIO(response.read()))


def read_text(zf, name):
    try:
        return zf.read(name).decode("utf-8", "replace")
    except Exception:
        return ""


def analyze(label, zf):
    names = zf.namelist()
    manifests = [n for n in names if n.endswith("addon.xml")]
    manifest = read_text(zf, manifests[0]) if manifests else ""
    version = re.search(r'<addon[^>]*version="([^"]+)"', manifest)
    dependencies = re.findall(r'<import[^>]*addon="([^"]+)"', manifest)
    py_names = [n for n in names if n.endswith(".py")]
    py_text = {n: read_text(zf, n) for n in py_names}
    all_text = "\n".join(py_text.values())
    sport_files = [
        n for n in names
        if any(k in n.casefold() for k in ("sport", "schedule", "live", "broadcast"))
    ]
    method_count = len(re.findall(r"^\s*(?:async\s+)?def\s+\w+\s*\(", all_text, re.M))
    class_count = len(re.findall(r"^\s*class\s+\w+", all_text, re.M))
    host_count = len(set(re.findall(r"https?://([A-Za-z0-9.-]+)", all_text)))
    raw_github_refs = len(re.findall(r"https?://raw\.githubusercontent\.com/", all_text))
    mutable_branch_refs = len(re.findall(r"raw\.githubusercontent\.com/[^\s'\"]+/(?:main|master)/", all_text))
    cdn_import = "cdnImport" in all_text
    load_source = "load_source" in all_text
    signature_words = any(x in all_text.casefold() for x in ("ed25519", "verify_signature", "sha256", "sha-256", "signature"))
    sports_plugin_refs = len(re.findall(r"script\.crew\.sports", all_text, re.I))
    m3u8_refs = len(re.findall(r"\.m3u8", all_text, re.I))
    schedule_terms = len(re.findall(r"schedule|broadcast|fixture|scoreboard", all_text, re.I))
    keyword_files = []
    for file_name, text in py_text.items():
        counts = {
            key: len(re.findall(pattern, text, re.I))
            for key, pattern in {
                "sports": r"sports?",
                "football": r"football",
                "schedule": r"schedule",
                "daddylive": r"daddylive",
                "live": r"live",
            }.items()
        }
        if any(counts.values()):
            keyword_files.append({"path": file_name, "counts": counts})
    cdn_body = ""
    for file_name, text in py_text.items():
        start = text.find("def cdnImport")
        if start >= 0:
            ends = [pos for pos in (text.find("\\ndef ", start + 1), text.find("\\nclass ", start + 1)) if pos >= 0]
            end = min(ends) if ends else len(text)
            cdn_body = text[start:end]
            break
    try:
        cdn_tokens = [
            token.string for token in tokenize.generate_tokens(io.StringIO(cdn_body).readline)
            if token.type == tokenize.NAME
        ]
    except Exception:
        cdn_tokens = []
    cdn_identifiers = sorted(set(cdn_tokens))
    cdn_integrity = any(
        term in cdn_identifiers
        for term in ("sha256", "sha256sum", "md5", "verify_signature", "ed25519", "hmac", "checksum")
    )
    sport_context = {}
    for suffix in ("indexers/navigator.py", "indexers/lists.py"):
        for file_name, text in py_text.items():
            if file_name.endswith(suffix):
                hits = []
                for line_number, line in enumerate(text.splitlines(), 1):
                    if re.search(r"sport", line, re.I):
                        safe_line = re.sub(r"""(["'])(?:\\\\.|(?!\\1).)*?\\1""", "'[literal]'", line.strip())
                        hits.append({"line": line_number, "text": safe_line[:240]})
                sport_context[suffix] = hits[:30]
    return {
        "package": label,
        "zip_entries": len(names),
        "version": version.group(1) if version else "not found",
        "dependencies": dependencies,
        "python_files": len(py_names),
        "sport_related_file_paths": sport_files[:80],
        "class_count": class_count,
        "method_count": method_count,
        "external_host_count": host_count,
        "raw_github_import_count": raw_github_refs,
        "mutable_branch_reference_count": mutable_branch_refs,
        "cdnImport_present": cdn_import,
        "load_source_present": load_source,
        "signature_or_hash_terms_present": signature_words,
        "script_crew_sports_reference_count": sports_plugin_refs,
        "m3u8_string_count": m3u8_refs,
        "schedule_related_term_count": schedule_terms,
        "sports_word_count": len(re.findall(r"sport", all_text, re.I)),
        "cdnImport_call_count": all_text.count("cdnImport"),
        "cdnImport_integrity_check_in_function": cdn_integrity,
        "cdnImport_identifiers": cdn_identifiers[:80],
        "sport_context": sport_context,
        "keyword_files": keyword_files[:80],
    }


def main():
    for label, url in PACKAGES.items():
        try:
            zf = fetch_zip(url)
            print(json.dumps(analyze(label, zf), ensure_ascii=False))
        except Exception as exc:
            print(json.dumps({"package": label, "error": str(exc)[:240]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
