"""Optional URL prefix for serving FilterHelm behind a reverse proxy."""
from __future__ import annotations

import os
import re


def _from_environment() -> str:
    raw = os.environ.get("FILTERHELM_BASE_PATH", "").strip()
    if not raw or raw == "/":
        return ""
    if not raw.startswith("/"):
        raise RuntimeError("FILTERHELM_BASE_PATH must start with '/'")
    path = raw.rstrip("/")
    if not re.fullmatch(r"(?:/[A-Za-z0-9._~-]+)+", path) or any(
        segment in {".", ".."} for segment in path.split("/")
    ):
        raise RuntimeError(
            "FILTERHELM_BASE_PATH segments must contain only A-Z, a-z, 0-9, '.', '_', '~', "
            "or '-' and cannot be '.' or '..'"
        )
    return path


BASE_PATH = _from_environment()
APP_PATH = f"{BASE_PATH}/app"
