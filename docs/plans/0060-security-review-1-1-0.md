# 0060 — Security review fixes and release 1.1.0

Status: in-review          <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0060-security-review-1-1-0
Base: feature/0059-configurable-base-path, or `main` once 0059 has merged
Author: Claude (architect)
Date: 2027-01-01

## Problem

A full security review on 2027-01-01 found two issues worth a prompt release and several
smaller ones. An unauthenticated client can drive FilterHelm to about 2.6 GB of memory with
60 concurrent sign-in requests. A signed-in session can send a stored Pi-hole password to a
different host by editing the instance URL. Plan 0059 makes the second issue more relevant,
because apps that share FilterHelm's hostname also share its browser origin. Released
version 1.0.9 has both issues.

### Findings

Each finding was reproduced against an isolated data directory, except S6 and S8, which come
from reading the code.

| ID | Severity | Finding | Evidence |
| --- | --- | --- | --- |
| S1 | High | Sign-in hashes run without a concurrency limit. Each Argon2 verification uses 64 MiB, and unknown usernames are hashed too. | 60 concurrent unauthenticated sign-ins raised peak memory from 136 MB to 2,627 MB |
| S2 | Medium | `PATCH /api/instances/{name}` keeps the stored password when the URL changes or TLS verification is turned off. The next request sends the password to the new host. | The password went to a new `http://` address after a URL-only edit |
| S3 | Medium | The lockout counts failures after hashing, so parallel guesses pass the check together. | 36 of 40 parallel guesses were verified. The limit is 5 |
| S4 | Medium | Adding, editing, and removing an instance writes no audit entry. The README and design doc say every configuration change is audited. | Only `login` was logged after an add, an edit, and a removal |
| S5 | Low | Validation errors (422) return the submitted input, including passwords. | Both the instance and sign-in endpoints echoed the password |
| S6 | Low | `audit.record()` creates the log with the default umask, then tightens it to `0600`. The `0700` data directory limits exposure. | Code reading |
| S7 | Low | API responses set no `Cache-Control`, so a browser may keep query logs and audit entries after sign-out. | Header absent on `/api/audit-log` |
| S8 | Low | `session_user()` runs a `DELETE` for unknown tokens. It takes a write lock on the event loop, before the rate limiter. | SQLite blocks a `DELETE` that matches no row while another connection is writing |
| S9 | Low | The publish workflow leaves the checkout credential on disk for later steps. | `persist-credentials` is not set |
| S10 | Dev only | `js-yaml` (high), `minimatch`, and `@isaacs/nonrecursive-glob-match` (moderate) have denial-of-service advisories. None ship in the bundle. | `npm audit` reports 3, and 0 with `--omit=dev` |

### Areas reviewed with no change needed

| Area | Result |
| --- | --- |
| Outbound policy | Every DNS answer is screened, the address is pinned, and redirects are off. TLS still checks the original hostname |
| Cross-site requests | The origin check covers every unsafe method, and the cookie is `SameSite=Strict` |
| Proxy mode | Fails closed on an untrusted source or a duplicate identity header |
| Frontend | No HTML injection sinks. Browser storage holds only the theme |
| Pi-hole errors | Messages are fixed strings. The 11 dismissed CodeQL alerts are still false positives |
| Mutations | Sequential, compared first, and audited, apart from S4 |
| Backups | Size, entry count, compression, and encryption checks are in place |
| Python packages | OSV reports no advisory for either lock file |
| Base image | The tag still resolves to the pinned `6d1ef73b…`, and no OS package is upgradable |
| Docs site | `npm audit` reports 0 |
| Pi-hole FTL | v6.9.1 is still the latest, reviewed in 0054 |

## Scope

In:
- Fixes for S1 to S10.
- Docs that describe the new behavior.
- App version 1.0.9 → 1.1.0, because this release also carries the base path feature.
- Rebuilt `app/static/ui/`.

Out:
- Merging, tagging `v1.1.0`, pushing the GitHub mirror, and publishing advisories. The user
  does these. See "Release order".
- GitHub repository settings. See "Maintainer follow-ups".
- Python, framework, and major frontend upgrades. None fixes an advisory.
- Audit log rotation. The app's rate limit bounds growth from failed sign-ins per address.
- Multi-factor sign-in, roles, and encryption of `secrets.yml`.
- FastAPI's `/docs` and `/openapi.json`. They require sign-in.

## Approach

**S1 and S3, sign-in.** `AuthManager.authenticate()` will do three things in order.

1. Take one of 2 hashing slots, and wait up to 5 seconds for it. Two slots cap hashing at
   128 MiB.
2. Reserve the attempt in one `BEGIN IMMEDIATE` transaction, which counts recent attempts and
   inserts a new one. Parallel guesses can no longer share a count.
3. Verify the password. On success, clear the attempts for that username.

If no slot frees up, the route returns 503 with `Retry-After`. This does not count as a failed
attempt. A flood can still slow sign-in, so the README keeps its advice to rate-limit at the
proxy.

**S2, instance edits.** The server will require the app password again when the URL changes or
TLS verification goes from on to off. Someone who only holds a session cannot supply it. The
form will mark the field as required in the same cases, but the server makes the decision.

**S4, auditing.** The three instance routes will write audit entries through the existing
`_audit_landed_write()`. Entries record whether the password changed and never include it.

**S5, validation errors.** One `RequestValidationError` handler will return only `type`, `loc`,
and `msg`. The frontend reads only `msg`.

Rejected:
- **Cheaper Argon2 settings.** They weaken stored hashes and still scale with concurrency.
- **Lockout by client address.** Behind a proxy, all clients share one address. The README
  documents this.
- **Asking for the FilterHelm password on instance edits.** It does not work in proxy mode.
- **Dropping the stored password when the URL changes.** The instance would stop working with
  no clear reason.

### Release order

1. Merge 0059, then 0060, by fast-forward. Each merge deploys to production.
2. Push `main` to GitHub after the denylist test passes, then tag `v1.1.0`.
3. Publish GitHub advisories for S1 and S2 once the release exists, as `SECURITY.md` promises.

This plan describes unpatched issues in 1.0.9. Do not push it to GitHub before the fix.

### Maintainer follow-ups

- Turn on secret scanning push protection for the GitHub repository. It is off.
- Consider a GitHub ruleset that blocks force pushes to `main`. The repository has no rulesets.

## Files

- `app/auth.py` — S1, S3, and S8.
- `app/routes/auth.py` — 503 response when sign-in is busy.
- `app/routes/api.py` — S2 and S4.
- `app/main.py` — S5 handler.
- `app/http_hardening.py` — S7 headers.
- `app/audit.py` — S6.
- `frontend/src/instancePassword.ts` — new; decides when the form needs the password.
- `frontend/src/instancePassword.test.ts` — new; its tests.
- `frontend/src/pages/InstancesPage.tsx` — S2 form rule and help text.
- `frontend/package-lock.json` — S10 and the version.
- `frontend/package.json`, `app/__init__.py` — version only.
- `app/static/ui/` — rebuilt bundle.
- `.github/workflows/publish-image.yml` — S9.
- `tests/test_auth.py`, `tests/test_api.py`, `tests/test_audit.py`,
  `tests/test_http_hardening.py`, `tests/test_supply_chain.py` — tests listed below.
- `README.md`, `docs/design.md`, `site/src/content/docs/guides/manage-instances.mdx` — docs.
- `docs/plans/0060-security-review-1-1-0.md` — Status updates only.

## Steps

1. **Branch.** Claude creates the branch from the base above before handoff.
2. **`app/auth.py`, S1 and S3.**
   - Add `MAX_LOGIN_ATTEMPTS = 5`, `MAX_CONCURRENT_HASHES = 2`, `HASH_WAIT_SECONDS = 5.0`, and
     `class LoginBusyError(RuntimeError)`.
   - Give each `AuthManager` a `threading.BoundedSemaphore(MAX_CONCURRENT_HASHES)`.
   - Add `_reserve_attempt(remote_addr, username, now) -> bool`. In one `BEGIN IMMEDIATE`
     transaction it deletes rows older than 15 minutes, counts rows for the username, returns
     `False` at the limit, and otherwise inserts the attempt.
   - In `authenticate()`, acquire the semaphore with the timeout and raise `LoginBusyError` on
     failure. Then reserve the attempt, verify, and release the semaphore in `finally`. Remove
     the insert that follows a failed verification. Keep the dummy hash for unknown usernames.
   - Keep `login_allowed()` as the route's early check, using the new constant.
3. **`app/auth.py`, S8.** In `session_user()`, run the `DELETE` only when a row exists and has
   expired. Return `None` directly when there is no row.
4. **`app/routes/auth.py`.** Catch `LoginBusyError` and raise a 503 with the detail
   `Sign-in is busy; try again shortly` and `Retry-After: 5`. Write no audit entry for it.
5. **`app/routes/api.py`, S2.** In `instance_update()`, inside `instances_mutation()`, read the
   current instance. When `app_password` is missing, return 422 if the normalized `base_url`
   differs from the current one, or if `verify_ssl` goes from `True` to `False`. Use the detail
   `Enter the app password again to change the URL or turn off TLS verification`. Make no
   change to the instance or credential in that case.
6. **`app/routes/api.py`, S4.** After each successful save, call `_audit_landed_write()` as
   described in Contracts. `instance_save()` logs `instance_update` when it replaces an
   existing name. `instance_update()` logs nothing when no field and no password changed.
7. **`app/main.py`, S5.** Register a handler for `RequestValidationError`. Return status 422 and
   the shape in Contracts.
8. **`app/http_hardening.py`, S7.** In `SecurityHeadersMiddleware`, add
   `cross-origin-opener-policy: same-origin` and `cross-origin-resource-policy: same-origin` to
   every response. Add `cache-control: no-store` when the path is not `APP_PATH` or below it.
   Keep the rule that an existing header wins.
9. **`app/audit.py`, S6.** Open the log through `os.open()` with `O_APPEND | O_CREAT | O_WRONLY`
   and mode `0o600`. Keep the `chmod` for files that already exist.
10. **Frontend.**
    - Add `needsAppPassword(original, next): boolean` in `instancePassword.ts`. Both arguments
      have `base_url` and `verify_ssl`. Compare `new URL(...).origin`, and return `true` when the
      new URL does not parse.
    - In `InstancesPage.tsx`, watch both fields with `Form.useWatch`. While editing, make
      `app_password` required when the helper returns `true`, and change the help text to
      `Enter the app password again because the URL or TLS setting changed.` Otherwise keep the
      current text.
11. **Workflow, S9.** Add `persist-credentials: false` to the checkout step in
    `publish-image.yml`.
12. **Dependencies, S10.** Run `cd frontend && npm ci && npm audit fix`. The lock must move only
    `js-yaml` to 4.3.3, `minimatch` under `@typescript-eslint/typescript-estree` to 11.0.33, and
    `@isaacs/nonrecursive-glob-match` to 1.1.15. `package.json` must not change. Stop and report
    any other move.
13. **Docs.**
    - `README.md`: under Authentication, state that lockout also holds for parallel attempts and
      that busy sign-ins return 503. Under Credential storage, state when the app password is
      needed again. Add instance changes to the audit list. Add the new headers to HTTP
      hardening.
    - `docs/design.md`, section 6: add instance changes to "Traceable", and the re-entry rule to
      "Credentials stay out of plain config".
    - `manage-instances.mdx`: say that changing the URL or turning off TLS verification needs the
      app password again.
14. **Version.** Run `./.venv/bin/python scripts/bump_version.py minor`. It must set `1.1.0`.
15. **Checks.** Run `npm run build`, `npm run lint`, and `npm test` in `frontend/`. Stage
    `app/static/ui/`, then run the rest of Acceptance criteria.

Step 12 needs `registry.npmjs.org`. If the network fails, stop and report.

## Contracts

`PATCH /api/instances/{name}` — the request shape does not change. `app_password` stays optional
in the Pydantic model and in `InstanceUpdate` in `api.ts`. It returns a new 422 when it is
missing and Step 5 requires it.

`POST /api/auth/login` — new response when sign-in is busy:

```text
503  Retry-After: 5
{"detail": "Sign-in is busy; try again shortly"}
```

Every 422 from request validation keeps its list shape and loses `input`, `ctx`, and `url`:

```json
{"detail": [{"type": "missing", "loc": ["body", "base_url"], "msg": "Field required"}]}
```

Audit entries, with the instance name in the existing `instance` field:

| Action | `before` | `after` |
| --- | --- | --- |
| `instance_add` | `{}` | `{base_url, notes, verify_ssl}` |
| `instance_update` | `{base_url, notes, verify_ssl}` | `{base_url, notes, verify_ssl, password_changed}` |
| `instance_delete` | `{base_url, notes, verify_ssl}` | `{}` |

There is no new configuration key and no database schema change. `GET /api/version` returns
`1.1.0`.

## Tests

`tests/test_auth.py`:
- `test_parallel_failures_do_not_exceed_the_lockout` — 20 threads start together with a wrong
  password, and a counting stub hasher is called exactly 5 times.
- `test_password_hashing_is_bounded` — a blocking stub hasher never sees more than
  `MAX_CONCURRENT_HASHES` callers at once.
- `test_login_reports_busy_when_no_hash_slot_is_free` — with the slots held and the wait patched
  to near zero, `authenticate()` raises `LoginBusyError` and stores no attempt. The route returns
  503 with `Retry-After`.
- `test_successful_login_clears_attempts` — a correct password after 4 failures succeeds and
  resets the count.
- `test_unknown_session_token_does_not_write` — while another connection holds
  `BEGIN IMMEDIATE`, `session_user("unknown")` returns `None` without an error.

`tests/test_api.py`:
- `test_instance_update_requires_password_when_destination_changes` — a URL change without a
  password returns 422, and the instance and credential stay the same. With a password it
  succeeds.
- `test_instance_update_requires_password_to_disable_tls` — same checks for `verify_ssl`. Turning
  verification on needs no password.
- `test_instance_changes_are_audited` — add, replace, update, and delete write the entries in
  Contracts. No entry contains the password. A no-op update writes nothing.
- `test_validation_errors_do_not_echo_input` — uses `TestClient(app)` and posts an invalid sign-in
  body with a marker password. The response is 422 without the marker.
- Change `test_instance_update_preserves_password_when_left_blank` to edit only the notes.
- Change `test_instance_can_disable_tls_verification` and the success case in
  `test_instance_update_validates_resolved_destination` to supply `app_password`.

`tests/test_audit.py::test_audit_log_is_created_private` — with a umask of `0o022` and `os.chmod`
stubbed out, the new file has mode `0600`. Restore the umask afterward.

`tests/test_http_hardening.py::test_security_headers_are_added_to_responses` — also check the two
cross-origin headers, `no-store` on an API path, and no `cache-control` on an `/app/` path.

`tests/test_supply_chain.py::test_publish_checkout_does_not_persist_credentials` — the checkout
step sets `persist-credentials` to `False`.

`frontend/src/instancePassword.test.ts` — unchanged values and a trailing slash return `false`.
A changed host, scheme, or port, an invalid URL, and turning verification off return `true`.
Turning verification on returns `false`.

## Invariants at risk

- **5, credentials stay in the backend.** S2 and S5 make this stronger. Audit entries hold a
  `password_changed` flag and no password.
- **6, outbound requests use `app/url_policy.py`.** `instance_update()` still calls
  `resolve_instance_destination()` before it saves.
- **7, every route is behind the auth middleware.** No route is added, and the public paths do
  not change.
- **8, compiled frontend is committed.** Step 15 rebuilds the bundle from a clean `npm ci`.
- **9, `main` is production.** Work stays on the branch until the user merges.
- **1–4.** Not near. No Pi-hole mutation, gravity, or scheduling code changes. The semaphore
  creates no background work.

## Acceptance criteria

- [ ] `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest` is green.
- [ ] `cd frontend && npm run build && npm run lint && npm test` passes, and `app/static/ui/` is
      committed.
- [ ] `cd frontend && npm audit` reports 0, and only the three packages in Step 12 moved.
- [ ] `cd site && npm ci && npm run build` passes, and `npm audit` reports 0.
- [ ] `./.venv/bin/python -c "import app; print(app.__version__)"` prints `1.1.0`.
- [ ] The diff touches no file outside the Files list.
- [ ] Reviewer only: the 60-request sign-in burst stays below 400 MB peak memory. It reached
      2,627 MB before the fix.
- [ ] Reviewer only: 40 parallel wrong guesses for one user cause at most 5 verifications.
- [ ] Reviewer only: in a browser, editing only the notes needs no password. Changing the URL
      marks the password as required.
- [ ] Reviewer only: the Audit log page shows instance add, edit, and remove entries.
- [ ] Before merge: an independent `/codex:adversarial-review --base main` pass, because this
      changes authentication.
