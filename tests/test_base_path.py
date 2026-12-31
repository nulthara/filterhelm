from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest

from app.base_path import _from_environment


ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        ("", ""),
        ("/", ""),
        ("/dns", "/dns"),
        ("/dns/", "/dns"),
        ("/dns/filterhelm/", "/dns/filterhelm"),
    ],
)
def test_base_path_from_environment(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("FILTERHELM_BASE_PATH", raising=False)
    else:
        monkeypatch.setenv("FILTERHELM_BASE_PATH", value)
    assert _from_environment() == expected


@pytest.mark.parametrize(
    "value",
    ["dns", "///", "/dns//nested", "/dns/./nested", "/dns/../admin", "/dns?next=/", "/dns#fragment", r"/dns\admin", "/dns /nested", "/dns/%2e%2e/admin", "/dns%2Fnested"],
)
def test_base_path_rejects_invalid_values(monkeypatch, value):
    monkeypatch.setenv("FILTERHELM_BASE_PATH", value)
    with pytest.raises(RuntimeError, match="FILTERHELM_BASE_PATH"):
        _from_environment()


def _run_prefixed_app(base_path: str, data_dir: Path) -> dict:
    script = r"""
import json
import os
from fastapi.testclient import TestClient
from app.main import app

prefix = os.environ["FILTERHELM_BASE_PATH"].rstrip("/")

def get(client, path):
    response = client.get(path, follow_redirects=False)
    return {"status": response.status_code, "location": response.headers.get("location")}

with TestClient(app) as client:
    result = {
        "index": get(client, prefix + "/"),
        "index_without_slash": get(client, prefix),
        "ui": get(client, prefix + "/app/"),
        "ui_without_slash": get(client, prefix + "/app"),
        "asset": get(client, prefix + "/app/favicon.svg"),
        "auth": get(client, prefix + "/api/auth/status"),
        "protected": get(client, prefix + "/api/version"),
        "old_auth": get(client, "/api/auth/status"),
    }
print(json.dumps(result))
"""
    env = os.environ.copy()
    env.update(
        FILTERHELM_BASE_PATH=base_path,
        FILTERHELM_DATA=str(data_dir),
        FILTERHELM_COOKIE_SECURE="false",
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize("base_path", ["/dns", "/dns/filterhelm"])
def test_custom_base_path_routes_auth_and_static_ui(base_path):
    with tempfile.TemporaryDirectory() as data_dir:
        result = _run_prefixed_app(base_path, Path(data_dir))

    assert result["index"]["status"] == 307
    assert result["index"]["location"] == f"{base_path}/app/"
    assert result["index_without_slash"]["status"] in {307, 308}
    assert result["index_without_slash"]["location"].endswith(f"{base_path}/")
    assert result["ui"]["status"] == 200
    assert result["ui_without_slash"]["status"] in {307, 308}
    assert result["ui_without_slash"]["location"].endswith(f"{base_path}/app/")
    assert result["asset"]["status"] == 200
    assert result["auth"]["status"] == 200
    assert result["protected"]["status"] == 401
    assert result["old_auth"]["status"] == 401
