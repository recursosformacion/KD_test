# -*- coding: utf-8 -*-
"""Build the installable Kodi ZIP locally (mirrors .github/workflows/package.yml)."""
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
ADDON_ID = "plugin.video.matchfinder"
EXCLUDE = {".git", ".github", "tests", "package", "dist", "pruebas", "__pycache__",
           ".pytest_cache", "build_zip.py"}

version = ET.parse(ROOT / "addon.xml").getroot().attrib["version"]
staging = ROOT / "package" / ADDON_ID
shutil.rmtree(ROOT / "package", ignore_errors=True)


def ignore(_directory, names):
    return [n for n in names if n in EXCLUDE or n.endswith(".pyc")]


shutil.copytree(ROOT, staging, ignore=ignore)

vendor = staging / "resources" / "lib" / "vendor"
subprocess.check_call([
    sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
    "--no-compile", "--target", str(vendor), "Telethon==1.42.0", "segno==1.6.1",
])
for cache in vendor.rglob("__pycache__"):
    shutil.rmtree(cache, ignore_errors=True)

assert (vendor / "telethon").is_dir()
assert (vendor / "segno").is_dir()
for dependency in ("pyaes", "rsa", "pyasn1"):
    assert any(vendor.glob(dependency + "*")), dependency

output = ROOT / "dist" / "{}-{}.zip".format(ADDON_ID, version)
output.parent.mkdir(exist_ok=True)
if output.exists():
    output.unlink()
with ZipFile(output, "w", ZIP_DEFLATED) as archive:
    for path in sorted((ROOT / "package").rglob("*")):
        if path.is_file():
            archive.write(path, path.relative_to(ROOT / "package").as_posix())
with ZipFile(output) as archive:
    names = set(archive.namelist())
    for required in ("addon.xml", "addon.py", "service.py", "resources/settings.xml",
                     "resources/language/resource.language.en_gb/strings.po",
                     "resources/lib/vendor/telethon/__init__.py"):
        assert "{}/{}".format(ADDON_ID, required) in names, required
shutil.rmtree(ROOT / "package", ignore_errors=True)
print("ZIP creado: {} ({} bytes)".format(output, output.stat().st_size))
