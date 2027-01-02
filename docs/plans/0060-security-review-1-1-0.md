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
| S11 | High | The adversarial review found that S2 is incomplete. Saving an instance writes the new URL before the new password, and readers fetch the two separately. | With a paused or failed password write, the old password went to the new host through both `PATCH` and `POST`. A request holding the old instance sent the new password to the old host |
| S12 | High | The second adversarial review found that the first S11 fix fails when a keyring is missing at startup and returns later. The old password is stored under the instance name, so it is found again. | After a move without the keyring and a restart with it, the old password went to the new host |
| S13 | Medium | The first S11 fix deletes the old password before it saves the instance, so a failed save loses a working password. | An edit and a removal with a failed instance write both left `No credential stored` |
| S14 | Medium | The third adversarial review found that a keyring which accepts a write without storing it loses the password. The save is reported as successful, and the old password is then removed. | A sweep of 112 fault combinations lost the password this way in 30 of them. None sent a wrong password |
| S15 | Low | Audit entries copy a stored URL as it is. An old or hand-edited `instances.yml` can hold a URL with a password in it. | Updating and removing such an instance both wrote the password to `audit.log` |
| S16 | Medium | The fourth adversarial review found that Step 16 made `get()` check `secrets.yml` when a working keyring has no entry. For an instance from 1.0.9, that file can hold the password of an earlier address. | With a stale file entry and a lost keyring entry, 1.0.9 sent nothing and this branch sent the old password to the new host |
| S17 | Medium | The rollback note says to remove the `credential_id` lines. That keeps the new URL and brings back the password stored under the name. | After a move during a keyring outage and that rollback, 1.0.9 sent the old password to the new host |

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
- Fixes for S1 to S17.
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

**S11 to S13, matching passwords to destinations.** Each stored password gets its own random ID,
and the instance record in `instances.yml` names that ID.

1. Store the new password under a new ID.
2. Save the instance with its new URL and the new ID. This is one atomic file replacement, and it
   switches the URL and the password together.
3. Remove the old password. A failure here is logged and is harmless, because no instance names
   that ID any more.

Step 1 reads the password back. If the keyring does not return it, the password goes to
`secrets.yml`, and the save fails if it cannot be read from there either.

If step 1 or 2 fails, the instance keeps its old URL and its old password. A request holds one
instance record, so it can never pair one record's URL with another record's password.

Instances saved by 1.0.9 have no ID. They keep using the password stored under their name until
someone enters a password for them. No migration runs.

**Rollback cost.** Version 1.0.9 cannot read `instances.yml` once an instance has a
`credential_id`. Rolling back needs the data directory from before the upgrade. Removing the
`credential_id` lines is not safe, because it pairs the new URL with the older password.

**Known limit.** Version 1.0.9 can leave an old password in `secrets.yml` when a host gains a
keyring and an instance then moves. If the keyring later fails or is missing, both versions read
that old password for an instance with no ID. The app cannot tell it from a valid one, because a
headless host also has only the file. The reverse also happens: after a move during a keyring
outage, the keyring holds the old password and is read first. Version 1.0.9 does the same in both
cases. Entering the password once in 1.1.0 gives the instance an ID and stops later sends, but
listing the instances first can still send the old password. The upgrade guide says to move a stale
`secrets.yml` away before the upgrade. Hosts that never had a keyring are not affected.

**Follow-up.** Plan 0061 will cover instances with no ID: conflicting stores, a prompt to enter the
password again, and the ID check in `get()`, which goes by the shape of the key. It will also cover
the other low-severity findings from the final review.

Rejected:
- **Passwords stored by name, with a lock and a verified delete.** This was the first S11 fix. It
  cannot see a keyring that is missing at startup, and a failed save loses the old password.
- **Storing the destination beside each password.** It changes the format of every stored
  password and needs a migration.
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
- `app/routes/api.py` — S2, S4, S11 to S13, and S15.
- `app/config.py` — S11 to S14, credential IDs and store behavior.
- `app/routes/lookup.py`, `app/routes/query_log.py`, `app/routes/drift.py`,
  `app/routes/groups.py`, `app/routes/clients.py`, `app/routes/domains.py` — S11, `_client()` only.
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
- `tests/test_config.py` — S11 to S13 store tests.
- `docs/upgrade-and-backup.md` — rollback note.
- `tests/test_lookup.py`, `tests/test_query_log.py`, `tests/test_drift.py`, `tests/test_groups.py`,
  `tests/test_clients.py`, `tests/test_domains.py` — fixture changes only, if S11 needs them.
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
16. **`app/config.py`, S11 to S13.** This replaces the first S11 fix in commit `25caab2`.
    - Add `credential_id: str = ""` as the last field of `Instance`. Add a read-only property
      `credential_key`, which returns `f"{name}:{credential_id}"` when there is an ID and `name`
      otherwise.
    - `save_instances()` writes `credential_id` only when it is set. `load_instances()` needs no
      change.
    - Remove `password_for()`.
    - `CredentialStore.get()`: when the keyring read returns `None`, also check `secrets.yml`. A
      password saved there during a keyring outage must stay readable afterward.
    - `CredentialStore.delete()`: remove the `secrets.yml` entry first. Then try the keyring delete
      and call the keyring's `get_password()` directly. Raise `CredentialStoreError` if that read
      raises or still returns a password. Include no keyring exception text.
17. **Route readers.** In `api._connection()` and all seven `_client()` functions, read the password
    with `credentials.get(instance.credential_key)`. Take no lock.
18. **Route writers.** In `instance_save()` and `instance_update()`, inside `instances_mutation()`:
    - With a password: set `credential_id` to `secrets.token_hex(16)`, call
      `credentials.set(instance.credential_key, password)`, then `save_instances()`. This applies
      to every supplied password, including one for an unchanged URL.
    - Without a password: keep the current `credential_id`.
    - If `set()` or `save_instances()` raises, try to delete the new password, log the exception
      type only, and return the matching 503 in Contracts. Write no audit entry.
    - After a successful save, write the audit entry. Then, if the key changed, delete the
      previous key. If that fails, log a warning with the exception type and still return success.
    - In `instance_delete()`, save the instance list first. If that raises, return its 503 and keep
      the password. Then delete the password, and only log a failure.
    - Never include `credential_id` in an API response or an audit entry.
19. **Docs.**
    - `README.md`, Credential storage: remove the two sentences added for the first S11 fix, about
      a failed password write and an unreadable keyring. Say that a failed save keeps the old URL
      and password.
    - `docs/upgrade-and-backup.md`: add the rollback cost from Approach.
    - `docs/design.md`, the data file table: say that `instances.yml` also holds the ID of each
      stored password, which is not a secret.
20. **`app/config.py`, S14.** `CredentialStore.set()` confirms the write.
    - After `set_password()`, call the keyring's `get_password()`. Return only if it equals the
      password.
    - If either call raises, or the value differs, write the password to `secrets.yml`.
    - Then raise `CredentialStoreError` with a fixed message if `self.get()` does not return the
      password.
21. **`app/routes/api.py`, S15.** `_instance_audit_fields()` passes the URL through
    `normalize_instance_url()`. On `URLPolicyError` it records `[invalid URL]`. The stored URL and
    the API responses do not change.
22. **`app/config.py`, S16.** In `CredentialStore.get()`, fall through to `secrets.yml` after a
    keyring read of `None` only when the key ends in `:` and 32 lowercase hex characters. For any
    other key, return `None`, as 1.0.9 does. A keyring read that raises still falls through for
    every key. This replaces the `get()` rule in Step 16.
23. **`docs/upgrade-and-backup.md`, S17.**
    - Downgrade: remove the advice to delete the `credential_id` lines. Say to restore the data
      directory from before the upgrade, and not to edit `credential_id` by hand. Say that a host
      with an OS keyring may need its passwords entered again, because the keyring is not in the
      data directory.
    - Version notes: for 1.1.0, give the steps for a host which has used both an OS keyring and
      `secrets.yml`: back up, move a stale `secrets.yml` away, upgrade, and enter each app password
      once. Hosts that never had a keyring need no steps.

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

`POST /api/instances`, `PATCH /api/instances/{name}`, and `DELETE /api/instances/{name}` — new
responses when a local write fails:

```text
503  {"detail": "The app password could not be stored; the instance was not changed"}
503  {"detail": "The instance could not be saved; nothing was changed"}
503  {"detail": "The instance could not be removed; nothing was changed"}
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

`instances.yml` gains one optional key per instance:

```yaml
credential_id: 9f2c4e...   # 32 hex characters; absent until a password is entered in 1.1.0
```

There is no new environment variable and no database schema change. `GET /api/version` returns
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
- `test_destination_change_never_mixes_passwords` — for `PATCH` and a `POST` replacement, pause
  once after `credentials.set()` and once after `save_instances()`. At each pause, clients built
  from the old and the current instance never pair the old password with the new URL, or the new
  password with the old URL. Use events with timeouts, not sleeps.
- `test_failed_password_write_changes_nothing` — for `PATCH` and `POST`, `set()` raises. The
  response is the first 503, the old URL and password still work, and nothing is audited.
- `test_failed_instance_write_changes_nothing` — for `PATCH`, `POST`, and `DELETE`,
  `save_instances()` raises. The response is the matching 503, the old URL and password still
  work, the new password is gone from the store, and nothing is audited.
- `test_failed_cleanup_does_not_fail_the_change` — for `PATCH` and `DELETE`, deleting the old
  password raises. The change succeeds and is audited, and the log has no password.
- `test_legacy_instance_keeps_its_password` — an instance with no ID reads the password under its
  name. A notes-only edit adds no ID. Entering a password adds one and removes the old entry.
- `test_all_clients_use_the_instance_credential` — parametrized over `_client()` in all seven route
  modules. With entries stored under both the name and the ID, each builds its client with the
  password for the ID.
- `test_credential_id_is_not_exposed` — the ID is absent from instance responses and audit entries.
- `test_audit_redacts_an_invalid_stored_url` — update and delete an instance whose stored URL holds
  a username, password, and query token. The audit entry has `[invalid URL]` and no part of the
  secrets.

`tests/test_config.py`:
- `test_credential_id_round_trips` — the ID survives a save and load, and is not written when empty.
- `test_old_password_stays_unused_after_keyring_recovery` — save with a stub keyring, move the
  instance with no keyring, then restart with the keyring. The new password is used.
- `test_credential_get_checks_file_when_keyring_has_no_entry` — a key with an ID reads the file. A
  plain name does not.
- `test_stale_file_password_stays_unused_after_upgrade` — an instance with no ID has a new URL, an
  old password in `secrets.yml`, and no keyring entry. With a working keyring, its connection test
  reports `No credential stored` and builds no client.
- `test_rotation_with_silent_keyring_keeps_a_password` — start with a password in `secrets.yml` and
  a keyring whose operations all do nothing. The new password is readable after a rotation.
- `test_credential_set_raises_when_nothing_was_stored` — neither store returns the password.
- `test_keyring_faults_never_mix_or_lose_passwords` — a fault sweep. The instance starts with the
  keyring present or absent. During a move, the keyring's `get`, `set`, and `delete` each work,
  raise, or do nothing, or the keyring is absent, and `save_instances()` works or fails.
  Check once during the fault and once after a restart with a working keyring.
  - The password read for the saved URL is never the other URL's password.
  - After a success, the new password is readable both times.
  - After a failure, the old URL and password are back once the keyring works.
- `test_credential_delete_reports_a_password_it_could_not_remove` — an entry that remains and an
  unreadable keyring both raise `CredentialStoreError`. A missing entry does not. The
  `secrets.yml` entry is removed in every case.

Remove the tests that belong to the first S11 fix. Every test uses a stub or fake store.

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

- **5, credentials stay in the backend.** S2, S5, and S11 to S13 make this stronger. Audit entries hold a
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
- [ ] Reviewer only: the S11 to S13 probes show no old password at a new host, no new password at an
      old host, and no lost password after a failed write.
- [ ] Before merge: an independent `/codex:adversarial-review --base main` pass, because this
      changes authentication.
