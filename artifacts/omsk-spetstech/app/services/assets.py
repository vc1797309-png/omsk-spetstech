from __future__ import annotations

import os
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"


def static_asset_version() -> str:
    configured = os.getenv("STATIC_ASSET_VERSION", "").strip()
    if configured:
        return configured
    files = [
        path
        for folder in ("css", "js", "images")
        for path in (STATIC_DIR / folder).glob("*")
        if path.is_file()
    ]
    if not files:
        return "1"
    return str(max(path.stat().st_mtime_ns for path in files))


def versioned_asset_url(url: str, version: str) -> str:
    if not url.startswith("/") or not version:
        return url
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}v={version}"
