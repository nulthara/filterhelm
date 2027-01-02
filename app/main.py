"""FastAPI entrypoint. Run with: uvicorn app.main:app --host 127.0.0.1 --port 8420

Binds to loopback by default in the run command above, not baked into the
app itself — see docs/design.md §6/§7 for the localhost-only rule when run
on a workstation, versus a hosted deployment behind a reverse proxy where it needs
to bind the container's own interface instead. Keep that decision in the
process manager / systemd unit, not here.
"""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.auth_middleware import AuthenticationMiddleware
from app.base_path import APP_PATH, BASE_PATH
from app.http_hardening import (
    HardeningConfig,
    RateLimitMiddleware,
    RequestBodyLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.routes import api, audit_log, auth, clients, domains, drift, groups, lookup, query_log
from app.security import SameOriginMiddleware

hardening = HardeningConfig.from_environment()
app = FastAPI(title="FilterHelm")


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    detail = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


app.add_middleware(SameOriginMiddleware)
app.add_middleware(
    RateLimitMiddleware,
    requests=hardening.rate_limit_requests,
    window_seconds=hardening.rate_limit_window_seconds,
)
app.add_middleware(AuthenticationMiddleware, manager=auth.manager)
app.add_middleware(RequestBodyLimitMiddleware, max_bytes=hardening.max_body_bytes)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hardening.trusted_hosts, www_redirect=False)
app.add_middleware(SecurityHeadersMiddleware)
app.include_router(api.router, prefix=BASE_PATH)
app.include_router(auth.router, prefix=BASE_PATH)
app.include_router(domains.router, prefix=BASE_PATH)
app.include_router(groups.router, prefix=BASE_PATH)
app.include_router(clients.router, prefix=BASE_PATH)
app.include_router(drift.router, prefix=BASE_PATH)
app.include_router(lookup.router, prefix=BASE_PATH)
app.include_router(query_log.router, prefix=BASE_PATH)
app.include_router(audit_log.router, prefix=BASE_PATH)


@app.get(f"{BASE_PATH}/")
def index():
    return RedirectResponse(f"{APP_PATH}/")


if BASE_PATH:
    app.add_api_route(BASE_PATH, index, methods=["GET", "HEAD"], include_in_schema=False)

app.add_api_route(APP_PATH, index, methods=["GET", "HEAD"], include_in_schema=False)
app.mount(APP_PATH, StaticFiles(directory="app/static/ui", html=True), name="ui")
