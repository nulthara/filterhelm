# 0059 — Serve FilterHelm under a configurable URL path

Status: in-review          <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0059-configurable-base-path
Author: Claude (architect)
Date: 2027-01-01

## Problem

FilterHelm only works at the root of a hostname. Users who serve several apps from one
hostname cannot put it under a path such as `/dns`. A contributor, `llitz`, submitted
[GitHub pull request 3](https://github.com/nulthara/filterhelm/pull/3), which adds a
`FILTERHELM_BASE_PATH` setting. Review found the design sound. It also found one sign-in
bug, a redirect that can drop to `http://`, loose prefix validation, and missing docs.

## Scope

In:
- The contributor's commit `b3aca6f`, cherry-picked with its author kept.
- Session lookup that tolerates several `filterhelm_session` cookies in one request.
- Path-only redirects for `<base>` and `<base>/app`.
- An allowlist for the characters in `FILTERHELM_BASE_PATH`.
- Tests for the three fixes and for the cookie path.
- Docs for the setting, its security tradeoff, and the deploy probe limit.

Out:
- A version bump, tag, or release. This change ships with a later release that includes a
  security review. See "Merge timing".
- Prefix support in `deploy/filterhelm-redeploy` and `.gitea/workflows/deploy.yml`.
- Reverse proxies that strip the prefix before forwarding.
- Moving FastAPI's `/docs`, `/redoc`, and `/openapi.json` under the prefix. They stay at
  the root, behind authentication.
- Any frontend change beyond the contributor's commit.

## Approach

Keep the contributor's design. The backend mounts its routers, UI, and auth exemptions
under the prefix. The frontend calls `../api/...` and loads assets relative to the page, so
one committed build works at every prefix. The UI never changes its URL path, so the
relative URLs always resolve from `<base>/app/`.

Our fixes go on top as separate commits, which keeps the contributor's commit intact.

**Several session cookies.** A browser that holds a cookie for `/` and one for `/dns` sends
both, with the same name. `SimpleCookie` keeps the last one, which is the `/` cookie, so a
valid `/dns` session returns 401. The middleware will try each value in order and accept the
first valid session. Logout will revoke every session token in the request. The lookup stops
at 8 tokens, because each one costs a database query on unauthenticated requests.

**Redirects.** Starlette's automatic slash redirect builds an absolute URL from the request
scheme. That scheme is `http` when the app does not trust the proxy's forwarded headers.
Explicit routes that return a path-only `Location` avoid this.

Rejected:
- **A cookie name derived from the prefix.** It avoids the collision, but the lookup fix is
  smaller and also covers two installs under nested prefixes.
- **Clearing the `/` cookie at login.** It would sign the user out of a separate FilterHelm
  at the root of the same host.
- **Uvicorn's `--root-path`.** It needs a second setting that must match the proxy, and the
  middleware would still need to handle the prefix.
- **Merging on GitHub.** `CONTRIBUTING.md` routes accepted pull requests through the forge.

### Merge timing

The branch stays unmerged until the user starts the release that will carry it. Merging to
`main` deploys to production and puts the change in whatever release is cut next. That
release needs its own plan for the security review and version bump.

If `main` moves first, rebase the branch and keep the contributor as author. Resolve any
conflict in `app/static/ui/` by rebuilding, never by hand.

## Files

From the cherry-picked commit:
- `README.md` — new section, "Serve under a URL path".
- `app/base_path.py` — new; parses the setting into `BASE_PATH` and `APP_PATH`.
- `app/auth_middleware.py` — public paths follow the prefix.
- `app/http_hardening.py` — the rate-limit exemption follows the prefix.
- `app/main.py` — routers and the UI mount follow the prefix.
- `app/routes/auth.py` — the cookie path follows the prefix.
- `frontend/src/api.ts`, `frontend/src/api.test.ts`, `frontend/vite.config.ts` — relative URLs.
- `app/static/ui/` — rebuilt bundle.
- `tests/test_base_path.py`, `tests/test_http_hardening.py` — new tests.

Changed by our follow-up:
- `app/base_path.py` — character allowlist.
- `app/auth.py` — new `session_tokens()` helper.
- `app/auth_middleware.py` — tries each session token.
- `app/routes/auth.py` — logout revokes each session token.
- `app/main.py` — explicit redirect routes.
- `tests/test_base_path.py`, `tests/test_auth.py` — tests listed below.
- `README.md`, `docs/deploy.md`, `docs/design.md`,
  `site/src/content/docs/guides/install-options.mdx` — docs.
- `docs/plans/0059-configurable-base-path.md` — Status updates only.

## Steps

1. **Claude, before handoff.** Fetch `origin`, create the branch from `origin/main`, fetch
   `pull/3/head` from the `github` remote, and run `git cherry-pick -x b3aca6f`. Codex starts
   from that commit and must not amend it or change its author.
2. **`app/base_path.py`.** Keep the empty, `/`, and leading-slash checks and the trailing-slash
   strip. Replace the remaining checks with a full match on `(?:/[A-Za-z0-9._~-]+)+`, and still
   reject `.` and `..` segments. Update the error text to name the allowed characters.
3. **`app/auth.py`.** Add
   `session_tokens(cookie_headers: Iterable[str]) -> list[str]`. It splits each header on `;`,
   matches the exact name `SESSION_COOKIE`, and returns the non-empty values in order without
   duplicates. It returns at most 8 values, through a named constant.
4. **`app/auth_middleware.py`.** In local mode, pass every `cookie` header value from
   `header_values` to `session_tokens()`. Call `session_user()` on each token and stop at the
   first user. Keep the `refresh_last_seen=not is_poll` behavior. Remove the unused
   `SimpleCookie` import. Proxy mode does not change.
5. **`app/routes/auth.py`.** In `logout()`, call `manager.delete_session()` for each token from
   `session_tokens(request.headers.getlist("cookie"))`. Delete only the cookie at this
   install's own path.
6. **`app/main.py`.**
   - Before the UI mount, add a route at `APP_PATH` that returns
     `RedirectResponse(f"{APP_PATH}/")`.
   - When `BASE_PATH` is set, also route `BASE_PATH` to `index`.
   - Both routes accept `GET` and `HEAD` and set `include_in_schema=False`.
7. **Tests.** Add and change the tests listed below.
8. **Docs.**
   - `README.md`, "Serve under a URL path": list the allowed characters. State that the proxy
     must not strip the prefix. Warn that other apps on the same hostname share FilterHelm's
     browser origin, so a compromised one could act as a signed-in user. Say that a dedicated
     hostname is safer, and that the HSTS header applies to the whole hostname.
   - `docs/deploy.md`, section 4: state that the redeploy script and workflow probe
     `/api/auth/status` at the root, so setting `FILTERHELM_BASE_PATH` there makes deploys
     report failure and roll back. Both probes must be edited first.
   - `docs/design.md`, container section: add one bullet on the setting and the shared origin.
   - `install-options.mdx`, "Serve over HTTPS": add a short paragraph on the setting with the
     same warning and a link to the README section.
9. **Checks.** Run everything in Acceptance criteria.

## Contracts

New environment variable:

| Key | Default | Accepted values |
| --- | --- | --- |
| `FILTERHELM_BASE_PATH` | unset, meaning root | Unset, `/`, or a path that starts with `/`. Segments use `A-Z a-z 0-9 . _ ~ -`. Trailing slashes are dropped. |

An invalid value raises `RuntimeError` at startup.

With the variable set to `/dns`:

| Item | Value |
| --- | --- |
| API | `/dns/api/...` |
| UI | `/dns/app/` |
| `GET` or `HEAD` on `/dns` and `/dns/app` | 307, `Location: /dns/app/` |
| Session cookie | `Path=/dns` |

Request and response bodies do not change, so the types in `frontend/src/api.ts` stay as they
are. There is no database change.

With the variable unset, one response differs from today. `/app` redirects to `/app/` instead
of an absolute URL.

## Tests

`tests/test_base_path.py`:
- `test_base_path_rejects_invalid_values` — add `/{x}`, `/dns;x`, `/dns:8`, `/dné`, and
  `/dns,x`.
- `test_base_path_from_environment` — add `/my-apps/filter_helm.v1~a`.
- `test_custom_base_path_routes_auth_and_static_ui` — `index_without_slash` and
  `ui_without_slash` must both have `location` equal to `f"{base_path}/app/"`. The
  contributor's version expects `<base>` to redirect to `<base>/`, so that assertion changes.
- `test_custom_base_path_session_cookie` — new, in the existing subprocess style. Set a
  password through `manager.set_password()`, log in with an `Origin` header that matches the
  host, and assert `Path=/dns` in `Set-Cookie`. Assert that `/dns/api/version` returns 200,
  that logout returns 204 with `Path=/dns`, and that the old token then returns 401.

`tests/test_auth.py`:
- `test_session_tokens_returns_each_distinct_value_in_order` — covers duplicates, empty values,
  other cookie names, a name that only contains the session name, several headers, and the cap.
- `test_authentication_middleware_accepts_any_valid_session_cookie` — a valid token passes
  before and after a stale one, and two stale tokens return 401.
- `test_logout_revokes_every_session_cookie` — with two live sessions in one request, both are
  revoked. Use a temporary `AuthManager` and stub `record`.

`tests/test_api.py::test_root_opens_react_app` must pass without changes.

## Invariants at risk

- **5, credentials stay in the backend.** The frontend learns no new values. The prefix is
  never sent to it.
- **7, every route is behind the auth middleware.** The public set moves with the prefix. The
  two redirect routes serve paths that are already public. Unprefixed `/api/...` returns 401
  when a prefix is set.
- **8, compiled frontend is committed.** The cherry-pick carries the bundle. A fresh build must
  match it.
- **9, `main` is production.** The branch waits for its release. An unset variable keeps the
  root mount, so merging does not move the production install.
- **1–4 and 6.** Not near. No mutation, scheduling, gravity, or outbound request code changes.

## Acceptance criteria

- [ ] `git log --format='%an'` shows the contributor as author of the cherry-picked commit.
- [ ] `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest` is green.
- [ ] `cd frontend && npm ci && npm run build && npm run lint && npm test` passes, and
      `git status` shows no change under `app/static/ui/`.
- [ ] `cd site && npm ci && npm run build` passes. `npm audit` shows nothing new.
- [ ] The app version is unchanged from `main`.
- [ ] The diff touches no file outside the Files list.
- [ ] Reviewer only: in a browser at `/dns`, sign-in, every page, reload, and sign-out work.
- [ ] Reviewer only: with a stale `/` session cookie added, the `/dns` session still works.
- [ ] Reviewer only: with the variable unset, the same browser check passes at the root.
- [ ] Reviewer only: through a local reverse proxy that forwards `/dns` unchanged, opening
      `/dns` without the slash lands on `/dns/app/` with the public scheme and host.
