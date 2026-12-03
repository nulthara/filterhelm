# 0051 — Security refresh, upcoming-FTL review, app_sudo hint, release 1.0.6

Status: in-review            <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0051-security-refresh-and-ftl-dev-review
Author: Claude (architect)
Date: 2026-12-02

## Problem

A security sweep on 2026-12-03 (UTC) found two new frontend advisories and some patch
drift. Pi-hole shipped no new release since plan 0050 reviewed FTL v6.9 and Core v6.6.
FTL's `development` branch is 1,045 commits past v6.9, so this plan also reviews what the
next FTL release will change.

- **cross-spawn GHSA-ghv9-86vm-4v8m** (critical) affects `>=7.0.0 <7.1.0`. It allows
  command injection on Windows only, when spawning batch files. It reaches FilterHelm only
  through `eslint` (a dev tool), and builds run on Linux. It is not exploitable here.
- **minimatch GHSA-c859-jr93-m5j4** (moderate) affects `>=7.4.0 <=11.0.7`. It joins
  GHSA-g3hv-75wg-m249 on the typescript-eslint chain that 0049 and 0050 accepted.
  typescript-eslint 8.74.0 depends on minimatch `^11.0.1`, which resolves to 11.0.10.
  That clears both advisories and retires the 0049 risk acceptance.
- **PyYAML 6.0.4** fixes exponential merge-key expansion (yaml/pyyaml#937). No advisory
  exists, but `app/config.py` parses YAML, so FilterHelm takes the fix.
- **Opaque config-write 403.** FTL refuses config writes from an app session unless the
  instance sets `webserver.api.app_sudo = true`, and the default is `false`. FilterHelm logs
  in with app passwords, so settings apply and local DNS host and CNAME writes fail on a
  default instance with `PATCH /api/config failed with HTTP 403` or similar. Neither the
  error nor the docs name the setting. FTL behaves this way since v6.0. Its `development`
  spec now documents the 403, which surfaced the gap. `run_action` already maps its 403 to
  a hint naming `webserver.api.allow_destructive`, and config writes get the same treatment.
- **Patch drift.** antd, vitest, `@types/react`, astro, certifi, uvicorn, argon2-cffi-bindings,
  annotated-doc, packaging and the base image digest have newer releases that pass the
  24-hour gate.

Audit results:

| Layer | Result |
| --- | --- |
| `pip-audit` runtime + dev locks | No known vulnerabilities |
| `frontend/` `npm audit` | 8 (1 critical cross-spawn, 7 moderate minimatch chain). 0 after this plan |
| `site/` `npm audit` | 0 |
| Base image `python:3.14-slim-trixie` | Tag moved `9aaa4740…` → `f57c4c23…` (built 2026-11-24). Same CPython 3.14.10. Security updates to OpenSSL, glibc and zlib. Two later trixie DSAs not yet in any image (see Container) |
| GitHub Actions | No advisories on any pinned action |

### Container

`dpkg-query -W` diff of the two base digests (87 packages each, amd64):

| Package | Old (`9aaa4740…`) | New (`f57c4c23…`) |
| --- | --- | --- |
| `openssl`, `libssl3t64`, `openssl-provider-legacy` | 3.5.7-1~deb13u3 | 3.5.9-1~deb13u1 |
| `libc6`, `libc-bin` | 2.41-12+deb13u4 | 2.41-12+deb13u5 |
| `zlib1g` | 1:1.3.dfsg+really1.3.1-1+b1 | 1:1.3.dfsg+really1.3.1-1+deb13u1 |
| `base-files` | 13.8+deb13u7 | 13.8+deb13u8 |

OpenSSL matters most. CPython's `ssl` module links `libssl3t64`, and httpx uses it for the
update check and for `verify_ssl` instances.

`apt list --upgradable` inside the new image, run 2026-12-03, shows two trixie security
updates published after the image was built:

| DSA | Package | Reachability |
| --- | --- | --- |
| DSA-6657-1 (CVE-2026-124851) | `libzstd1` 1.5.7+dfsg-1 → +deb13u1 | Low. CPython's `compression.zstd` links it, but FilterHelm never decompresses zstd, and httpx decodes zstd only with the `zstandard` package, which is not installed |
| DSA-6661-1 (CVE-2026-135901) | `passwd`, `login.defs` 1:4.17.4-2 → +deb13u1 | None at runtime. `useradd` runs once at build, and the container runs as UID 10001 with a `nologin` shell |

This plan takes the new digest and does not add an `apt-get upgrade` layer. Both DSAs will
arrive with the next upstream image rebuild, and an upgrade layer would make the image depend
on mirror state at build time instead of on the pinned digest.

### Pi-hole releases

| Component | Latest | Published | Reviewed in |
| --- | --- | --- | --- |
| FTL | v6.9 | 2026-11-11 | 0050 |
| Core | v6.6 | 2026-11-11 | 0050 |
| Web | v6.6.1 | 2026-10-17 | host UI only, not used |
| docker-pi-hole | 2026.11.0 | 2026-11-11 | bundles the above |

### Upcoming FTL (`development`, unreleased) compatibility review

The OpenAPI specs under `src/api/docs/content/specs/` were diffed between `v6.9` and
`development`, and commits since v6.9 were checked against `app/pihole_client.py` and its callers.

| FTL change | FilterHelm impact |
| --- | --- |
| Optional `item` query parameter on domains, lists, groups and clients routes; path and `item` must agree or FTL returns 400 | None. FilterHelm keeps the path form and never sends `item` |
| `/api/queries` filters gain byte limits (`domain`, `client_ip`, `client_name` 511; `status` 31); longer values return 400 | None in practice. `QueryLogQuery` caps `domain` and `client` at 253 characters, and `status` comes from a fixed set |
| Query log served from shared memory; in-memory database removed; `database.forceDisk` and `files.tmp_db` removed | None. `/api/queries` and `/api/info/database` schemas are unchanged, and FilterHelm never reads those config keys |
| `DELETE /api/lists` without an item returns 400 | None. `delete_adlist` always sends the address in the path |
| List entries ending in a dot are no longer stored | None. `_validate_exact_domain` strips trailing dots, and adlist URLs do not end in one |
| Temporary blocking status kept in memory, not in `dns.blocking.active` | None. FilterHelm reads state from `GET /api/dns/blocking` |
| `PATCH /api/config` and config array routes document 403 for app sessions without `webserver.api.app_sudo` | Documents v6.0 behaviour. FilterHelm surfaces it as a bare HTTP 403. Fixed in this plan with a named hint |
| `/api/config` and `/api/logs` replies built under the config lock | Fix helps. No behaviour change |
| `action/flush/arp` removed (deprecated since v6.0) | None. FilterHelm uses `action/flush/network` |

Apart from the `app_sudo` hint, FilterHelm needs no code change for the next FTL release as it stands today. Re-run this
review against the release notes when that release ships.

## Scope

In:
- Frontend lockfile: `antd` 6.7.0 → 6.7.2, `typescript-eslint` 8.72.2 → 8.74.0,
  `vitest` 5.1.0 → 5.1.2, `@types/react` 19.3.0 → 19.3.3, `cross-spawn` 7.0.6 → 7.1.2.
  All within existing `package.json` ranges. Rebuild `app/static/ui/`.
- Site: `astro` 7.4.11 → 7.4.14, accepting the transitive major `sisteransi` 1.0.5 → 2.0.1
  (see Approach).
- Runtime lock: `PyYAML` 6.0.3 → 6.0.4, `uvicorn` 0.54.0 → 0.55.0, `certifi`
  2026.10.23 → 2026.11.20, `argon2-cffi-bindings` 26.1.0 → 26.2.0, `annotated-doc`
  0.0.6 → 0.0.7. Matching `pyproject.toml` pins for PyYAML and uvicorn.
- Dev lock: `packaging` 26.3 → 26.4.
- Dockerfile base digest `9aaa4740…` → `f57c4c23…`.
- Config writes: map HTTP 403 from `patch_config`, `add_dns_host`, `delete_dns_host`,
  `add_dns_cname` and `delete_dns_cname` to a fixed message naming `webserver.api.app_sudo`.
- Document the `app_sudo` requirement in `docs/design.md` and the site's manage-instances guide.
- Retire the minimatch risk acceptance carried since 0049.
- Bump the app version to 1.0.6.

Out:
- `cryptography` 51.0.0 (major, published 2026-12-02 00:08 UTC). No advisory. It reaches
  FilterHelm only through `keyring` → `SecretStorage`. Needs its own plan.
- `httpx` 0.29.0. It is the outbound client under `url_policy`, so a 0.x minor needs its own plan.
- Pydantic 2.14, FastAPI 0.165, Starlette 1.10, `more-itertools` 11.2, `pycparser` 3.12.
  Same reasoning as 0049 and 0050.
- `@astrojs/starlight` 0.43 (0.x minor, breaking by convention).
- Major frontend tooling (ESLint 10, Vite 8, TypeScript 7, `@vitejs/plugin-react` 6,
  `globals` 17, `eslint-plugin-react-refresh` 0.5).
- GitHub Actions bumps. No advisories.
- An `apt-get upgrade` layer for DSA-6657-1 (libzstd) and DSA-6661-1 (shadow). See Container.
- Adopting FTL's `item` query parameter. FilterHelm can create a group or regex literally
  named `.` or `..` but cannot then edit or delete it through the path form. Only unreleased
  FTL accepts `item`, so this waits for a release. Added to pending follow-ups.
- Probing `app_sudo` during Test connection. App sessions cannot reliably read it, and a
  failed write already names the fix.
- Any `frontend/src/` change. The UI already shows the route's `detail` text.
- Upgrading `lab-pihole`, tagging `v1.0.6`, and pushing the GitHub mirror. The user does these.

## Approach

### Dependencies

Follow the AGENTS.md "Dependency updates" procedure, as in 0049 and 0050.

| Target | Published (UTC) | Notes |
| --- | --- | --- |
| antd 6.7.2 | 2026-11-23 07:55 | patch, ships in the bundle; pulls `@rc-component/*` patches |
| typescript-eslint 8.74.0 | 2026-11-23 17:06 | dev only; minimatch `^11.0.1` → 11.0.10, new dep `@isaacs/nonrecursive-glob-match` 1.1.0 (same author as minimatch) |
| cross-spawn 7.1.2 | 2026-11-29 03:57 | transitive via eslint `^7.0.6`; same sole publisher as 7.0.6 |
| vitest 5.1.2 | 2026-11-25 11:52 | dev only |
| @types/react 19.3.3 | 2026-11-25 14:37 | dev only |
| astro 7.4.14 | 2026-12-01 18:53 | patch; `engines.node` stays `>=22.23.4`; starlight 0.42.11 dedupes onto it |
| sisteransi 2.0.1 (transitive) | 2026-12-01 05:12 | accepted major, see below |
| PyYAML 6.0.4 | 2026-11-20 23:34 | merge-key expansion fix; cp314 wheels for x86_64 and aarch64 |
| uvicorn 0.55.0 | 2026-11-28 13:03 | drops Python 3.10, removes a 40 ms keep-alive delay, HTTP/WebSocket edge-case fixes; deps unchanged |
| certifi 2026.11.20 | 2026-11-20 23:37 | CA bundle refresh; used by the update check and `verify_ssl` instances |
| argon2-cffi-bindings 26.2.0 | 2026-11-13 07:15 | abi3 wheels; needs `cffi>=2` on 3.14, lock has 2.1.1 |
| annotated-doc 0.0.7 | 2026-11-18 11:06 | transitive via fastapi |
| packaging 26.4 | 2026-11-23 21:44 | dev only, via pytest |
| base image `f57c4c23…` | built 2026-11-24 04:59 | CPython 3.14.10; OpenSSL 3.5.9, glibc deb13u5, zlib deb13u1 |

#### Accepted transitive major: `sisteransi` 2.0.1

AGENTS.md sends npm majors to their own plan. This plan makes an explicit exception for one
transitive major that astro 7.4.14 forces.

- astro 7.4.14 raises `@clack/prompts` from `^1.8.1` to `^1.9.0`. `@clack/prompts` 1.9.0
  (2026-11-09) depends on `sisteransi` `^2.0.0`. Every later astro patch inherits this, so
  holding astro only defers the decision.
- `sisteransi` is a zero-dependency ANSI cursor helper. 2.x has the same sole maintainer
  (terkelg) as 1.0.5 and is published from GitHub Actions. 2.x is ESM-only and needs Node
  `>=20`; the site requires `>=22.23.4`.
- `@clack/prompts` drives only astro's interactive CLI (`astro add`, `astro create`). It is
  not part of `astro build`, and nothing from it reaches `site/dist/`.
- No other site package changes major. The bump also adds `napi-windows-process-start-time`
  0.1.0, a `win32`-only optional dependency of the vite/rolldown toolchain, published by
  sapphi-red through npm trusted publishing. It does not install on Linux.

A scratch dry-run of the Step 1 `npm update` produced `npm audit` 0 and left
`frontend/package.json` unchanged. A scratch dry-run of the astro bump produced `npm audit` 0.

### Config-write 403 hint

Add one static method to `PiholeClient` in `app/pihole_client.py`, next to `patch_config`:

```python
@staticmethod
def _check_config_write_allowed(resp: httpx.Response) -> None:
    if resp.status_code == 403:
        raise PiholeAPIError(
            "Pi-hole refused the config change (HTTP 403); check webserver.api.app_sudo on the instance",
            status_code=403,
        )
```

Call it first, right after the request, in `patch_config`, `add_dns_host`, `delete_dns_host`,
`add_dns_cname` and `delete_dns_cname`. Each method keeps its existing non-2xx error for
every other status. The message is a fixed string, so `tests/test_error_messages.py` accepts
it, and no upstream body reaches the browser.

Effects on callers in `app/routes/api.py`:

- `_api_error` still maps `PiholeAPIError` to 502 with `detail=str(exc)`. Only the text changes.
- `_cname_write_add` and `_cname_write_delete` retry-verify only on `status_code` 400 and 404.
  A 403 on attempt 0 re-raises at once, as any non-transport error does today.
- The local DNS edit and rollback paths catch `PiholeAPIError` without inspecting
  `status_code`, so their control flow is unchanged.

FTL can also answer 403 for a CLI session or read-only mode. "check" covers those without
claiming `app_sudo` is the only cause.

Rejected alternatives:
- A distinct exception subclass. No caller needs to branch on it, and the route mapping
  would stay 502 either way.
- `npm audit fix` instead of a named `npm update`. It moves the same packages but hides which
  ones changed. A named update keeps the lock diff reviewable against this plan.
- Holding uvicorn at 0.54. The request asks for bug fixes, uvicorn 0.55 carries only fixes and
  a Python-floor change, and its dependencies are unchanged.

## Files

- `frontend/package-lock.json` — antd, typescript-eslint, vitest, `@types/react`, cross-spawn trees.
- `frontend/package.json` — `version` only (Step 7).
- `site/package.json` — astro pin.
- `site/package-lock.json` — regenerated.
- `requirements.lock` — five pins; regenerated hashes for those blocks.
- `requirements-dev.lock` — packaging pin; regenerated hash.
- `pyproject.toml` — `pyyaml` and `uvicorn` pins.
- `Dockerfile` — base image digest.
- `app/pihole_client.py` — `_check_config_write_allowed` and five call sites.
- `tests/test_pihole_client.py` — one parametrized 403 test.
- `docs/design.md` — §5.1 Instances bullet.
- `site/src/content/docs/guides/manage-instances.mdx` — one sentence under Add an instance.
- Version files touched by `scripts/bump_version.py patch` (`app/__init__.py`,
  `frontend/package.json`, `frontend/package-lock.json`, as in 0050).
- `app/static/ui/` — rebuilt bundle.

## Steps

0. **Network.** `npm` and `scripts/lock_hashes.py` need `registry.npmjs.org` and `pypi.org`.
   If a network step fails, stop and report.
1. **Frontend deps.** `cd frontend && npm update antd typescript-eslint vitest @types/react cross-spawn`.
   `npm ls antd typescript-eslint vitest @types/react cross-spawn` must show 6.7.2, 8.74.0,
   5.1.2, 19.3.3 and 7.1.2. `npm audit` must report 0 vulnerabilities.
   `frontend/package.json` must not change in this step.
2. **Site.** In `site/package.json`, set `"astro": "7.4.14"`. Leave `@astrojs/starlight` at
   0.42.11. Run `cd site && npm install && npm run build && npm audit`. The build must pass
   and `npm audit` must report 0 vulnerabilities. `sisteransi` 2.0.1 is the only major
   version change allowed in `site/package-lock.json`. Stop on any other.
3. **Runtime lock.** In `requirements.lock`, change exactly these lines:
   - `annotated-doc==0.0.6 \` → `annotated-doc==0.0.7 \`
   - `argon2-cffi-bindings==26.1.0 \` → `argon2-cffi-bindings==26.2.0 \`
   - `certifi==2026.10.23 \` → `certifi==2026.11.20 \`
   - `PyYAML==6.0.3 \` → `PyYAML==6.0.4 \`
   - `uvicorn==0.54.0 \` → `uvicorn==0.55.0 \`

   In `pyproject.toml`, change `"uvicorn==0.54.0"` → `"uvicorn==0.55.0"` and
   `"pyyaml==6.0.3"` → `"pyyaml==6.0.4"`. Run `python3 scripts/lock_hashes.py`. Only those
   five blocks may change in `requirements.lock`.
4. **Dev lock.** In `requirements-dev.lock`, change `packaging==26.3 \` → `packaging==26.4 \`.
   Run `python3 scripts/lock_hashes.py requirements-dev.lock`. Only that block may change.
5. **Dockerfile.** Replace the digest on line 2 with
   `sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604`. Keep the tag.
6. **Venv.** `./.venv/bin/pip install --uploaded-prior-to P1D --require-hashes -r requirements.lock -r requirements-dev.lock`,
   then `./.venv/bin/pip check` and both `pip-audit -r … --disable-pip --no-deps` runs.
7. **Config-write hint.** In `app/pihole_client.py`, add `_check_config_write_allowed` as
   shown in Approach and call it immediately after the HTTP request in `patch_config`,
   `add_dns_host`, `delete_dns_host`, `add_dns_cname` and `delete_dns_cname`, before each
   method's existing status check.
8. **Tests.** In `tests/test_pihole_client.py`, add
   `test_config_writes_403_name_app_sudo`, parametrized over the five methods with
   arguments `({"dns": {"queryLogging": False}},)` for `patch_config` and
   `("192.168.1.10 nas.lan",)` / `("alias.lan,nas.lan",)` for the host and CNAME methods.
   Build the client as `test_run_action_403_names_allow_destructive` does, with a
   `MockTransport` that answers `403` and body `sensitive upstream details`. Assert
   `status_code == 403`, `'webserver.api.app_sudo' in str(exc)`, and the body text absent.
9. **Docs.** In `docs/design.md` §5.1 **Instances**, after the app-password bullet, add:
   "- Config writes (settings, local DNS records, CNAMEs) need `webserver.api.app_sudo` on
   the instance. Without it Pi-hole answers 403, and FilterHelm names the setting in the
   error." In `site/src/content/docs/guides/manage-instances.mdx`, append to the first
   paragraph under Add an instance: "To change settings or local DNS records, also set
   `webserver.api.app_sudo` to `true` on each instance. Without it Pi-hole refuses those
   changes, and FilterHelm names the setting in the error." Run
   `cd site && npm ci && npm run build`.
10. **Version.** `./.venv/bin/python scripts/bump_version.py patch` must apply `1.0.6` and
   touch only its version files.
11. **Checks.** `cd frontend && npm run build && npm run lint && npm test`, then
   `./.venv/bin/pytest`. Commit the rebuilt `app/static/ui/`.

## Contracts

No API shape, config key, DB, or `frontend/src/api.ts` change.

One error text changes. When an instance answers 403 to a config write, these routes return
502 with
`detail: "Pi-hole refused the config change (HTTP 403); check webserver.api.app_sudo on the instance"`:

- settings apply (`patch_config`)
- local DNS host add, edit and delete (`add_dns_host`, `delete_dns_host`)
- CNAME add, edit and delete (`add_dns_cname`, `delete_dns_cname`)

Partial-failure and rollback wrappers that already append context keep doing so around the
new text. `GET /api/update` reports `current: "1.0.6"` after the bump.

## Tests

New, `tests/test_pihole_client.py`:

- `test_config_writes_403_name_app_sudo` — five parametrized cases per Step 8.

Existing tests that guard the change and must pass unchanged:

- `tests/test_error_messages.py` — the new message is a fixed string.
- `tests/test_pihole_client.py::test_run_action_403_names_allow_destructive`.

- `tests/test_supply_chain.py` — `test_pyproject_pins_match_lock`, `test_versions_agree`,
  `test_requirements_lock_is_fully_hashed`, `test_dev_lock_is_fully_hashed`,
  `test_dockerfile_base_images_pinned_by_digest`, `test_dev_lock_does_not_overlap_runtime_lock`.
- `tests/test_config.py` — YAML loading under PyYAML 6.0.4.
- `tests/test_auth.py` — Argon2 hashing under argon2-cffi-bindings 26.2.0.
- `tests/test_repo_hygiene.py`, `tests/test_frontend_tables.py`, `tests/test_container.py`.
- `frontend/` vitest suite under vitest 5.1.2, and lint under typescript-eslint 8.74.0.

## Invariants at risk

- **5. FastAPI owns credentials.** The new message is a fixed string with no upstream body,
  URL or credential. The test asserts the upstream body stays out.
- **6. `url_policy`.** No new outbound URL. httpx stays at 0.28.1. certifi changes only the
  trust store that `verify=True` reads.
- **7. Auth middleware.** No route change. uvicorn 0.55 changes the server, not the ASGI app
  or its middleware.
- **1–4. Mutation rules.** The hint raises on the same responses that already raised, so no
  write, retry or rollback path changes. One instance at a time, diff-before-write intact.
  No scheduler.
- **8. Compiled frontend committed.** antd changes the bundle. Step 11 rebuilds and commits
  `app/static/ui/`. `site/dist/` stays uncommitted.
- **9. `main` is production.** Work stays on the feature branch. The merge redeploys 1.0.6.

## Acceptance criteria

- [ ] `git diff main --stat` lists only files in Files.
- [ ] `frontend/package.json` changes only in `version`; `npm ls` shows antd 6.7.2,
      typescript-eslint 8.74.0, vitest 5.1.2, `@types/react` 19.3.3, cross-spawn 7.1.2.
- [ ] `cd frontend && npm audit` reports 0 vulnerabilities.
- [ ] `site/package.json` pins astro 7.4.14 and starlight 0.42.11.
- [ ] `site/package-lock.json` changes no package's major version except `sisteransi`
      1.0.5 → 2.0.1.
- [ ] `cd site && npm ci && npm run build` succeeds; `npm audit` reports 0 vulnerabilities.
- [ ] `requirements.lock` pins annotated-doc 0.0.7, argon2-cffi-bindings 26.2.0,
      certifi 2026.11.20, PyYAML 6.0.4, uvicorn 0.55.0; no other block changes.
- [ ] `requirements-dev.lock` pins packaging 26.4; no other block changes.
- [ ] `pyproject.toml` pins `pyyaml==6.0.4` and `uvicorn==0.55.0`.
- [ ] `Dockerfile` pins `python:3.14-slim-trixie@sha256:f57c4c23…0a604`.
- [ ] Both `pip-audit` runs report no known vulnerabilities; `./.venv/bin/pip check` clean.
- [ ] `_check_config_write_allowed` is called in exactly the five methods named in Scope.
- [ ] `test_config_writes_403_name_app_sudo` passes for all five cases.
- [ ] `docs/design.md` and `manage-instances.mdx` mention `webserver.api.app_sudo`.
- [ ] `./.venv/bin/python -c "import app; print(app.__version__)"` prints `1.0.6`.
- [ ] `./.venv/bin/pytest` and `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest` green.
- [ ] `npm run build` + `npm run lint` + `npm test` clean; `app/static/ui/` committed.
- [ ] Reviewer only: `podman build -t filterhelm:0051 .` succeeds. In the image,
      `python -c "from importlib.metadata import version as v; print(v('uvicorn'), v('PyYAML'), v('certifi'))"`
      prints `0.55.0 6.0.4 2026.11.20`. The container starts and `GET /api/auth/status` answers 200.
- [ ] Reviewer only: in the built image, `dpkg-query -W openssl libc6 zlib1g` shows
      3.5.9-1~deb13u1, 2.41-12+deb13u5 and 1:1.3.dfsg+really1.3.1-1+deb13u1. Copy the
      Container tables into the PR description.
- [ ] Reviewer only: a visual check of antd 6.7.2 on Instances, Domains and Settings shows no
      regressions, and lab-pihole health renders every row.
