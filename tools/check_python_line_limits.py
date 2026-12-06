#!/usr/bin/env python3
"""Fail CI when a Python source or test module exceeds the project line limit."""
from pathlib import Path
import sys

MAX_LINES = 300
ROOT = Path(__file__).resolve().parents[1]
IGNORED_DIRS = {".git", ".venv", "venv", "__pycache__"}


def python_files():
    for path in ROOT.rglob("*.py"):
        if not any(part in IGNORED_DIRS for part in path.relative_to(ROOT).parts):
            yield path


def main():
    oversized = []
    for path in sorted(python_files()):
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > MAX_LINES:
            oversized.append((path.relative_to(ROOT), line_count))

    if oversized:
        for path, count in oversized:
            print("{}: {} líneas (máximo {})".format(path, count, MAX_LINES))
        return 1

    print("Todos los módulos Python tienen {} líneas o menos.".format(MAX_LINES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
