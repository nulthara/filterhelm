from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

from app.base_path import _from_environment


ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ""),
        ("", ""),
        ("/", ""),
        ("/my-apps/filter_helm.v1~a", "/my-apps/filter_helm.v1~a"),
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
    [
        "/{x}", "/dns;x", "/dns:8", "/dné", "/dns,x",
        "dns", "///", "/dns//nested", "/dns/./nested", "/dns/../admin", "/dns?next=/", "/dns#fragment", r"/dns\admin", "/dns /nested", "/dns/%2e%2e/admin", "/dns%2Fnested",
    ],
)
def test_base_path_rejects_invalid_values(monkeypatch, value):
    monkeypatch.setenv("FILTERHELM_BASE_PATH", value)
    with pytest.raises(RuntimeError, match="FILTERHELM_BASE_PATH"):
        _from_environment()


def _run_prefixed_app(base_path: str, data_dir: Path, script: str) -> None:
    env = os.environ.copy()
    env.update(
        FILTERHELM_BASE_PATH=base_path,
        FILTERHELM_DATA=str(data_dir),
        FILTERHELM_COOKIE_SECURE="false",
    )
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        env=env,
        check=True,
        text=True,
    )


@pytest.mark.parametrize("base_path", ["/dns", "/dns/filterhelm"])
def test_custom_base_path_routes_auth_and_static_ui(base_path, tmp_path):
    script = r"""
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
    assert result["index"]["status"] == 307
    assert result["index"]["location"] == f"{prefix}/app/"
    assert result["index_without_slash"]["status"] == 307
    assert result["index_without_slash"]["location"] == f"{prefix}/app/"
    assert result["ui"]["status"] == 200
    assert result["ui_without_slash"]["status"] == 307
    assert result["ui_without_slash"]["location"] == f"{prefix}/app/"
    assert result["asset"]["status"] == 200
    assert result["auth"]["status"] == 200
    assert result["protected"]["status"] == 401
    assert result["old_auth"]["status"] == 401
"""
    _run_prefixed_app(base_path, tmp_path, script)


def test_custom_base_path_session_cookie(tmp_path):
    script = r"""
from fastapi.testclient import TestClient
from app.auth import SESSION_COOKIE
from app.main import app
from app.routes.auth import manager

credentials = {"username": "admin", "password": "a sufficiently long password"}
manager.set_password(**credentials)
with TestClient(app, headers={"Origin": "http://testserver"}) as client:
    login = client.post("/dns/api/auth/login", json=credentials)
    assert login.status_code == 200
    assert "Path=/dns" in login.headers["set-cookie"].split("; ")
    token = login.cookies[SESSION_COOKIE]
    assert client.get("/dns/api/version").status_code == 200
    logout = client.post("/dns/api/auth/logout")
    assert logout.status_code == 204
    assert "Path=/dns" in logout.headers["set-cookie"].split("; ")
    headers = {"Cookie": f"{SESSION_COOKIE}={token}"}
    assert client.get("/dns/api/version", headers=headers).status_code == 401
"""
    _run_prefixed_app("/dns", tmp_path, script)
