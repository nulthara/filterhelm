"""Optional URL prefix for serving FilterHelm behind a reverse proxy."""
from __future__ import annotations

import os


def _from_environment() -> str:
    raw = os.environ.get("FILTERHELM_BASE_PATH", "").strip()
    if not raw or raw == "/":
        return ""
    if not raw.startswith("/"):
        raise RuntimeError("FILTERHELM_BASE_PATH must start with '/'")
    path = raw.rstrip("/")
    if (
        not path
        or "%" in path
        or "//" in path
        or any(char in path for char in "?#\\")
        or any(char.isspace() for char in path)
        or any(segment in {".", ".."} for segment in path.split("/"))
    ):
        raise RuntimeError(
            "FILTERHELM_BASE_PATH must be a normalized URL path without "
            "percent-encoding, query, fragment, whitespace, or '.'/'..' segments"
        )
    return path


BASE_PATH = _from_environment()
APP_PATH = f"{BASE_PATH}/app"
