from __future__ import annotations

import asyncio
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
from fastapi import HTTPException, Request, Response

from app.auth import AuthConfig, AuthManager, LoginBusyError, MAX_CONCURRENT_HASHES, session_tokens
from app.auth_middleware import AuthenticationMiddleware
from app.routes import auth


def local_manager(tmp_path):
    return AuthManager(tmp_path / "auth.db", AuthConfig(mode="local", cookie_secure=False))


def test_local_password_is_argon2_hashed_and_authenticates(tmp_path):
    manager = local_manager(tmp_path)
    manager.set_password("admin", "a sufficiently long password")

    with manager.connect() as database:
        stored = database.execute("SELECT password_hash FROM users WHERE username = 'admin'").fetchone()[0]

    assert stored.startswith("$argon2id$")
    assert "sufficiently long" not in stored
    assert manager.authenticate("admin", "a sufficiently long password", "127.0.0.1") is True
    assert manager.authenticate("admin", "wrong password", "127.0.0.1") is False


def test_new_auth_database_is_private(tmp_path):
    manager = local_manager(tmp_path)
    manager.initialize()

    assert manager.database.stat().st_mode & 0o777 == 0o600


def test_password_change_revokes_existing_sessions(tmp_path):
    manager = local_manager(tmp_path)
    manager.set_password("admin", "a sufficiently long password")
    token = manager.create_session("admin", now=100)
    assert manager.session_user(token, now=101) == "admin"

    manager.set_password("admin", "a different long password")

    assert manager.session_user(token, now=102) is None


def test_sessions_enforce_idle_and_absolute_expiration(tmp_path):
    config = AuthConfig(mode="local", cookie_secure=False, idle_seconds=10, absolute_seconds=20)
    manager = AuthManager(tmp_path / "auth.db", config)
    idle_token = manager.create_session("admin", now=100)
    absolute_token = manager.create_session("admin", now=100)

    assert manager.session_user(idle_token, now=111) is None
    assert manager.session_user(absolute_token, now=105) == "admin"
    assert manager.session_user(absolute_token, now=120) is None


def test_session_user_skips_last_seen_refresh_when_requested(tmp_path):
    manager = local_manager(tmp_path)
    token = manager.create_session("admin", now=100)

    assert manager.session_user(token, now=105, refresh_last_seen=False) == "admin"
    with manager.connect() as database:
        last_seen = database.execute(
            "SELECT last_seen FROM sessions WHERE token_hash = ?", (manager._token_hash(token),)
        ).fetchone()[0]
    assert last_seen == 100

    assert manager.session_user(token, now=106) == "admin"
    with manager.connect() as database:
        last_seen = database.execute(
            "SELECT last_seen FROM sessions WHERE token_hash = ?", (manager._token_hash(token),)
        ).fetchone()[0]
    assert last_seen == 106


def test_session_user_still_enforces_idle_expiry_when_refresh_skipped(tmp_path):
    manager = AuthManager(
        tmp_path / "auth.db",
        AuthConfig(mode="local", cookie_secure=False, idle_seconds=10),
    )
    token = manager.create_session("admin", now=100)

    assert manager.session_user(token, now=105, refresh_last_seen=False) == "admin"
    assert manager.session_user(token, now=111, refresh_last_seen=False) is None


def test_login_attempts_are_throttled(tmp_path):
    manager = local_manager(tmp_path)
    manager.set_password("admin", "a sufficiently long password")

    for _ in range(5):
        assert manager.authenticate("admin", "wrong", "192.0.2.1") is False

    assert manager.login_allowed("192.0.2.1", "admin") is False


def test_login_throttle_is_per_username_not_shared_ip(tmp_path):
    manager = local_manager(tmp_path)
    manager.set_password("alice", "a sufficiently long password")
    manager.set_password("bob", "a sufficiently long password")

    for _ in range(5):
        assert manager.authenticate("alice", "wrong", "192.0.2.1") is False

    assert manager.login_allowed("192.0.2.1", "alice") is False
    assert manager.login_allowed("192.0.2.1", "bob") is True


def test_existing_login_attempts_table_is_migrated(tmp_path):
    database_path = tmp_path / "auth.db"
    with sqlite3.connect(database_path) as database:
        database.execute(
            "CREATE TABLE login_attempts (remote_addr TEXT NOT NULL, attempted_at INTEGER NOT NULL)"
        )
    manager = local_manager(tmp_path)
    manager.set_password("admin", "a sufficiently long password")

    assert manager.authenticate("admin", "wrong", "192.0.2.1") is False
    assert manager.login_allowed("192.0.2.1", "admin") is True


def test_proxy_mode_requires_header_and_honors_allowlist(tmp_path):
    manager = AuthManager(
        tmp_path / "auth.db",
        AuthConfig(
            mode="proxy",
            proxy_header="X-Forwarded-User",
            proxy_users=frozenset({"kyrnveil"}),
            proxy_sources=("192.0.2.10",),
        ),
    )

    assert manager.proxy_user({}, "192.0.2.10") is None
    assert manager.proxy_user({"x-forwarded-user": "someone"}, "192.0.2.10") is None
    assert manager.proxy_user({"x-forwarded-user": "kyrnveil"}, "198.51.100.1") is None
    assert manager.proxy_user({"x-forwarded-user": "kyrnveil"}, "192.0.2.10") == "kyrnveil"


def middleware_status(manager, path, headers=None):
    messages = []

    async def downstream(scope, receive, send):
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "method": "GET",
        "path": path,
        "headers": [(key.encode(), value.encode()) for key, value in (headers or [])],
        "client": ("192.0.2.10", 1234),
    }
    asyncio.run(AuthenticationMiddleware(downstream, manager)(scope, receive, send))
    return next(item["status"] for item in messages if item["type"] == "http.response.start")


def test_authentication_middleware_protects_api_but_serves_login_app(tmp_path):
    manager = local_manager(tmp_path)

    assert middleware_status(manager, "/api/instances") == 401
    assert middleware_status(manager, "/app/") == 204
    assert middleware_status(manager, "/api/auth/status") == 204


def test_authentication_middleware_matches_only_app_path_boundary(tmp_path):
    manager = local_manager(tmp_path)

    assert middleware_status(manager, "/apple") == 401
    assert middleware_status(manager, "/app-config") == 401
    assert middleware_status(manager, "/app") == 204
    assert middleware_status(manager, "/app/") == 204
    assert middleware_status(manager, "/app/assets/x.js") == 204


def test_authentication_middleware_poll_header_skips_last_seen_refresh(tmp_path, monkeypatch):
    manager = local_manager(tmp_path)
    token = manager.create_session("admin", now=100)
    cookie = f"filterhelm_session={token}"
    monkeypatch.setattr("app.auth.time.time", lambda: 105)

    assert middleware_status(
        manager,
        "/api/status",
        [("cookie", cookie), ("x-filterhelm-poll", "1")],
    ) == 204
    with manager.connect() as database:
        last_seen = database.execute(
            "SELECT last_seen FROM sessions WHERE token_hash = ?", (manager._token_hash(token),)
        ).fetchone()[0]
    assert last_seen == 100

    monkeypatch.setattr("app.auth.time.time", lambda: 106)
    assert middleware_status(manager, "/api/status", [("cookie", cookie)]) == 204
    with manager.connect() as database:
        last_seen = database.execute(
            "SELECT last_seen FROM sessions WHERE token_hash = ?", (manager._token_hash(token),)
        ).fetchone()[0]
    assert last_seen == 106


def test_authentication_middleware_poll_header_does_not_resurrect_expired_session(
    tmp_path, monkeypatch
):
    manager = AuthManager(
        tmp_path / "auth.db",
        AuthConfig(mode="local", cookie_secure=False, idle_seconds=10),
    )
    poll_token = manager.create_session("admin", now=100)
    regular_token = manager.create_session("admin", now=100)
    monkeypatch.setattr("app.auth.time.time", lambda: 111)

    assert middleware_status(
        manager,
        "/api/status",
        [
            ("cookie", f"filterhelm_session={poll_token}"),
            ("x-filterhelm-poll", "1"),
        ],
    ) == 401
    assert middleware_status(
        manager,
        "/api/status",
        [("cookie", f"filterhelm_session={regular_token}")],
    ) == 401


def test_proxy_middleware_rejects_duplicate_identity_headers(tmp_path):
    manager = AuthManager(
        tmp_path / "auth.db",
        AuthConfig(mode="proxy", proxy_header="X-Forwarded-User", proxy_sources=("192.0.2.0/24",)),
    )

    assert middleware_status(
        manager,
        "/api/instances",
        [("x-forwarded-user", "kyrnveil"), ("x-forwarded-user", "attacker")],
    ) == 401


def test_version_route_requires_authentication(tmp_path) -> None:
    manager = local_manager(tmp_path)

    assert middleware_status(manager, "/api/version") == 401


def test_instance_count_route_requires_authentication(tmp_path) -> None:
    assert middleware_status(local_manager(tmp_path), "/api/instances/count") == 401


def test_update_route_requires_authentication(tmp_path) -> None:
    assert middleware_status(local_manager(tmp_path), '/api/update') == 401


def test_session_tokens_returns_each_distinct_value_in_order():
    headers = [
        "other=x; filterhelm_session=first; filterhelm_session=; old_filterhelm_session=x",
        "filterhelm_session=second; filterhelm_session=first",
    ]
    assert session_tokens(headers) == ["first", "second"]
    assert session_tokens([f"filterhelm_session={i}" for i in range(10)]) == [
        str(i) for i in range(8)
    ]


def test_authentication_middleware_accepts_any_valid_session_cookie(tmp_path):
    manager = local_manager(tmp_path)
    valid = f"filterhelm_session={manager.create_session('admin')}"
    stale = "filterhelm_session=stale"

    assert middleware_status(manager, "/api/version", [("cookie", f"{valid}; {stale}")]) == 204
    assert middleware_status(manager, "/api/version", [("cookie", f"{stale}; {valid}")]) == 204
    assert middleware_status(manager, "/api/version", [("cookie", valid), ("cookie", stale)]) == 204
    assert middleware_status(
        manager, "/api/version", [("cookie", f"{stale}; filterhelm_session=expired")]
    ) == 401


def test_logout_revokes_every_session_cookie(tmp_path, monkeypatch):
    manager = local_manager(tmp_path)
    monkeypatch.setattr(auth, "manager", manager)
    monkeypatch.setattr(auth, "record", lambda *args: None)
    tokens = [manager.create_session("admin") for _ in range(2)]
    headers = [(b"cookie", f"filterhelm_session={token}".encode()) for token in tokens]
    request = Request({"type": "http", "headers": headers})

    auth.logout(request, Response())

    for token in tokens:
        assert manager.session_user(token) is None


def test_parallel_failures_do_not_exceed_the_lockout(tmp_path):
    manager = local_manager(tmp_path)
    manager.set_password("admin", "a sufficiently long password")
    manager.hasher = Mock()
    manager.hasher.verify.return_value = False
    start = threading.Barrier(20)

    def attempt(_):
        start.wait(timeout=5)
        return manager.authenticate("admin", "wrong", "localhost")

    with ThreadPoolExecutor(20) as pool:
        assert list(pool.map(attempt, range(20))) == [False] * 20
    assert manager.hasher.verify.call_count == 5


def test_password_hashing_is_bounded(tmp_path):
    manager = local_manager(tmp_path)
    manager.initialize()
    lock = threading.Lock()
    full = threading.Event()
    release = threading.Event()
    active = peak = 0

    def verify(*args):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
            if active == MAX_CONCURRENT_HASHES:
                full.set()
        assert release.wait(5)
        with lock:
            active -= 1
        return False

    manager.hasher = Mock(verify=verify)
    with ThreadPoolExecutor(8) as pool:
        futures = [pool.submit(manager.authenticate, str(i), "wrong", "localhost") for i in range(8)]
        assert full.wait(5)
        release.set()
        assert all(f.result() is False for f in futures)
    assert peak == MAX_CONCURRENT_HASHES


def test_login_reports_busy_when_no_hash_slot_is_free(tmp_path, monkeypatch):
    manager = local_manager(tmp_path)
    manager.set_password("admin", "a sufficiently long password")
    monkeypatch.setattr("app.auth.HASH_WAIT_SECONDS", 0.001)
    monkeypatch.setattr(auth, "manager", manager)
    record = Mock()
    monkeypatch.setattr(auth, "record", record)
    for _ in range(MAX_CONCURRENT_HASHES):
        assert manager._hash_slots.acquire(blocking=False)
    with pytest.raises(LoginBusyError):
        manager.authenticate("admin", "wrong", "localhost")
    with pytest.raises(HTTPException) as caught:
        auth.login(auth.LoginInput(username="admin", password="wrong"), Request({"type": "http"}), Response())
    assert caught.value.status_code == 503
    assert caught.value.detail == "Sign-in is busy; try again shortly"
    assert caught.value.headers["Retry-After"] == "5"
    record.assert_not_called()
    with manager.connect() as database:
        assert database.execute("SELECT COUNT(*) FROM login_attempts").fetchone()[0] == 0


def test_successful_login_clears_attempts(tmp_path):
    manager = local_manager(tmp_path)
    manager.set_password("admin", "a sufficiently long password")
    for _ in range(4):
        assert not manager.authenticate("admin", "wrong", "localhost")
    assert manager.authenticate("admin", "a sufficiently long password", "localhost")
    with manager.connect() as database:
        assert database.execute("SELECT COUNT(*) FROM login_attempts").fetchone()[0] == 0


def test_unknown_session_token_does_not_write(tmp_path):
    manager = local_manager(tmp_path)
    with manager.connect() as database:
        database.execute("BEGIN IMMEDIATE")
        assert manager.session_user("unknown") is None
