# 0055 — Security refresh, PyYAML CVE, base image shadow update, release 1.0.8

Status: in-progress         <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0055-security-refresh
Base: feature/0054-ftl-6-9-1-compat @ a9a290a (local only; see Approach)
Author: Claude (architect)
Date: 2026-12-25

## Problem

A security sweep on 2026-12-25 (UTC) found one CVE fix in a runtime dependency, new
advisories in both npm trees, a base-image security update, and patch drift. This plan
also ships the 0053 tail and 0054 as release 1.0.8.

- **PyYAML 6.0.5** fixes CVE-2026-142207. Unbounded base-60 integer parsing in
  `SafeConstructor` lets a crafted scalar burn CPU. `app/config.py` calls `yaml.safe_load`
  on `instances.yaml` and the pending-gravity file. Both are local files the app writes,
  so exposure is low, but this is the parser FilterHelm uses. 6.0.5 also fixes merge-key
  regressions from 6.0.4.
- **semver GHSA-rfgr-cjwv-66j6** (moderate, ReDoS in range parsing) appears in both trees.
  The frontend gets `semver` 6.3.1 through `@vitejs/plugin-react` → `@babel/core`, and the
  site gets 7.8.5 through `astro` → `sharp`. The fixes are 6.3.2 and 7.8.6.
- **postcss-selector-parser GHSA-67xj-gfww-g738** (moderate, quadratic selector parsing)
  affects 7.0.0–7.1.7. The site's own override pins 7.1.6, and 7.1.8 fixes it.
- **domutils** (2 high, 4 moderate: GHSA-42h4-gpjh-8xhf, GHSA-67qx-9g9r-35qr and others)
  affects `<=4.0.2`. The site reaches `domutils` 3.2.2 through `astro` → `svgo` →
  `css-select` 6.0.0, the same chain as the `css-what` risk 0052 accepted. There is no fix
  in the 3.x line, so this plan accepts the risk (see Approach).
- **Base image** `python:3.14-slim-trixie` moved `03d49e06…` → `6d1ef73b…` (built
  2026-12-19). The only change is `shadow` 4.17.4-2 → 4.17.5-0+deb13u1 (`passwd`,
  `login.defs`), which is DSA-6661-1. Plan 0051 listed it as pending, and 0052's image
  still lacked it.
- **Patch drift.** antd, typescript-eslint, `@types/react`, Inter, uvicorn and Pygments.

Audit results:

| Layer | Before | After this plan |
| --- | --- | --- |
| `pip-audit` runtime + dev locks | No known vulnerabilities | No known vulnerabilities |
| `frontend/` `npm audit` | 1 moderate (`semver` 6.3.1) | 0 |
| `site/` `npm audit` | 10 (8 moderate, 2 high) | 7 (5 moderate, 2 high), all on the `svgo` chain |
| Base image | `03d49e06…`, `shadow` 4.17.4-2 | `6d1ef73b…`, `shadow` 4.17.5-0+deb13u1; `apt list --upgradable` empty |
| GitHub Actions | No advisories on any pinned action | Unchanged |
| Pi-hole | FTL v6.9.1 / Core v6.7 reviewed in 0054 | — |

## Scope

In:
- Frontend lockfile: `antd` 6.7.3 → 6.7.4, `typescript-eslint` 8.75.0 → 8.77.0,
  `@types/react` 19.3.3 → 19.3.4, `@fontsource-variable/inter` 5.3.1 → 5.3.2,
  `semver` 6.3.1 → 6.3.2, plus the transitive moves listed in Approach. All within
  existing `package.json` ranges. Rebuild `app/static/ui/` from a clean `npm ci`.
- Site: `@fontsource-variable/inter` pin 5.3.1 → 5.3.2, the `postcss-selector-parser`
  override 7.1.6 → 7.1.8, and `semver` 7.8.5 → 7.8.6 in the lock.
- Runtime lock: `PyYAML` 6.0.4 → 6.0.5, `uvicorn` 0.56.0 → 0.58.0. Matching
  `pyproject.toml` pins.
- Dev lock: `Pygments` 2.21.0 → 2.21.1.
- Dockerfile base digest `03d49e06…` → `6d1ef73b…`.
- `docs/site.md`: the override version text says 7.1.8.
- Record the `domutils` risk acceptance next to `css-what`.
- Bump the app version to 1.0.8.

Out:
- `antd` 6.7.5 (published 2026-12-24 13:59 UTC, inside the 24-hour gate).
- Python minors held since 0049: fastapi 0.168, starlette 1.11, httpx 0.29, pydantic 2.14
  (pydantic_core 2.50), cryptography 51, more-itertools 11.2, pycparser 3.12. pip-audit
  reports no advisory on the current pins. They still need a dedicated plan.
- `astro` 7.5.x and `@astrojs/starlight` 0.43. Neither fixes the `svgo` chain.
- An `overrides` entry forcing `domutils` 4.x or `css-what` 8.x onto `css-select` 6.
- Major frontend tooling (ESLint 10, Vite 8, TypeScript 7, `@vitejs/plugin-react` 6,
  `globals` 17, `eslint-plugin-react-refresh` 0.5).
- GitHub Actions bumps. No advisories.
- Any `app/` or `frontend/src/` code change.
- Merging, tagging `v1.0.8`, and pushing the GitHub mirror. The user does these.

## Approach

Follow the AGENTS.md "Dependency updates" procedure, as in 0049–0052.

| Target | Published (UTC) | Notes |
| --- | --- | --- |
| PyYAML 6.0.5 | 2026-12-15 00:31 | CVE-2026-142207; merge-key regression fixes |
| uvicorn 0.58.0 | 2026-12-16 10:15 | 0.57 adds opt-in `--timeout-lame-duck` (default 0). 0.58 makes `--http auto` / `--loop auto` prefer `zttp` / `zuvloop` when installed. Neither is in the hashed lock, so FilterHelm keeps h11 + asyncio. Deps unchanged (`click>=7.0`, `h11>=0.8`) |
| Pygments 2.21.1 | 2026-12-22 15:21 | dev only (pytest output); ReDoS fixes |
| antd 6.7.4 | 2026-12-14 05:55 | patch, ships in the bundle |
| typescript-eslint 8.77.0 | 2026-12-21 17:06 | dev only |
| @types/react 19.3.4 | 2026-12-14 16:42 | dev only |
| @fontsource-variable/inter 5.3.2 | 2026-12-12 12:22 | font files ship in the bundle and the site |
| semver 6.3.2 / 7.8.6 | 2026-11-02 | GHSA-rfgr-cjwv-66j6 |
| postcss-selector-parser 7.1.8 | 2026-11-08 16:10 | GHSA-67xj-gfww-g738 |
| base image `6d1ef73b…` | built 2026-12-19 03:02 | CPython 3.14.11, unchanged |

### Base branch

The user wants the 0053 tail, 0054 and this refresh merged together. Cut
`feature/0055-security-refresh` from `feature/0054-ftl-6-9-1-compat` at `a9a290a`. That
branch is local only, and it sits on `origin/feature/0053-apply-value-everywhere` at
`f9158a6`. 0055 touches none of 0053's or 0054's files except `app/static/ui/`, which it
rebuilds on top.

### Clean install before building

`frontend/node_modules` had drifted from the lockfile, holding antd 6.7.2 while the lock
said 6.7.3. 0054's first rebuild picked up the stale tree, and `a9a290a` fixed it. Every
build in this plan therefore runs after `npm ci`, so the bundle matches the lock.

### Transitive moves captured

A scratch dry-run of Step 1 changed `frontend/package-lock.json` as below, left
`frontend/package.json` byte-identical, and reported `npm audit` 0.

| Package | From → To | Pulled by | Published (UTC) |
| --- | --- | --- | --- |
| `@typescript-eslint/*` (10 packages: `eslint-plugin`, `parser`, `project-service`, `scope-manager`, `tsconfig-utils`, `type-utils`, `types`, `typescript-estree`, `utils`, `visitor-keys`) | 8.75.0 → 8.77.0 | typescript-eslint | 2026-12-21 |
| `ignore` (under `@typescript-eslint/eslint-plugin`) | 7.0.17 → 7.0.18 | eslint-plugin | 2026-12-15 07:56 |
| `minimatch` (under typescript-estree) | 11.0.12 → 11.0.22 | typescript-estree | 2026-12-22 20:45 |
| `brace-expansion` (under typescript-estree) | 5.1.4 → 5.1.6 | minimatch | 2026-12-17 09:29 |
| `@isaacs/nonrecursive-glob-match` | 1.1.0 → 1.1.10 | minimatch 11.0.22 (`^1.1.10`) | 2026-12-22 20:34 |

The site dry-run changed `@fontsource-variable/inter` (5.3.2), `postcss-selector-parser`
(7.1.8) and `semver` (7.8.6), and dropped `cssesc`, which 7.1.8 no longer requires. The
runtime lock gains no new package. PyYAML, uvicorn and Pygments keep their dependency sets.

### domutils risk acceptance

The `domutils` advisories are fixed only in 4.1.x, which needs `domhandler` ^6.
`css-select` 6.0.0 requires `domutils` ^3.2.2, and `svgo` 4.1.0 (latest, 2026-08-24) pins
`css-select` ^6. The facts match 0052's `css-what` acceptance:

- `svgo` runs at `astro build` time on SVGs authored in this repo (`site/src/assets/`).
  No user input reaches it, and nothing from it runs in `site/dist/` or the app.
- `npm audit fix --force` would downgrade astro to 5.x.
- An override would hand `css-select` a major version of `domutils` it does not declare.

The risk is accepted as build-time only. Revisit when `svgo` moves to `css-select` 7 or
astro drops `svgo`. After this plan, `npm audit` in `site/` reports exactly 7 findings:
`css-what` and `svgo`, `astro`, `@astrojs/mdx`, `@astrojs/starlight` (moderate), plus
`domutils` and `css-select` (high).

Rejected alternatives:
- Holding uvicorn at 0.56. 0.57 and 0.58 add only opt-in behaviour, and FilterHelm installs
  neither `zttp` nor `zuvloop`.
- `npm audit fix` instead of named updates. Named updates keep the lock diff reviewable
  against the table above.
- Removing the `postcss-selector-parser` override. `@expressive-code/core` 0.44.x still
  depends on `postcss-nested` 6.2.0, which `docs/site.md` names as the removal condition.

## Files

- `frontend/package-lock.json` — direct and transitive moves above, plus the version bump.
- `frontend/package.json` — `version` only (Step 8).
- `site/package.json` — Inter pin and `postcss-selector-parser` override.
- `site/package-lock.json` — regenerated.
- `requirements.lock` — PyYAML and uvicorn pins; regenerated hashes for those blocks.
- `requirements-dev.lock` — Pygments pin; regenerated hashes for that block.
- `pyproject.toml` — `pyyaml` and `uvicorn` pins.
- `Dockerfile` — base image digest.
- `docs/site.md` — override version text.
- `app/__init__.py` — version, through `scripts/bump_version.py`.
- `app/static/ui/` — rebuilt bundle.
- `docs/plans/0055-security-refresh.md` — status updates only.

## Steps

0. **Network.** `npm`, `pip` and `scripts/lock_hashes.py` need `registry.npmjs.org` and
   `pypi.org`. If a network step fails, stop and report.
1. **Frontend deps.** `cd frontend && npm ci && npm update antd typescript-eslint @fontsource-variable/inter @types/react semver`.
   `npm ls antd typescript-eslint @fontsource-variable/inter @types/react` must show 6.7.4,
   8.77.0, 5.3.2 and 19.3.4, and `npm ls semver` must show 6.3.2 under `@babel/core`.
   `npm audit` must report 0. `frontend/package.json` must not change in this step. The
   lock diff must match the direct moves in Scope plus the transitive table. Stop on any
   other package move.
2. **Site.** In `site/package.json`, set `"@fontsource-variable/inter": "5.3.2"` and
   `"overrides": { "postcss-selector-parser": "7.1.8" }`. Leave `astro` and
   `@astrojs/starlight` unchanged. Run `cd site && npm install && npm update semver`.
   Only `@fontsource-variable/inter`, `postcss-selector-parser`, `semver` and the removed
   `cssesc` may change in `site/package-lock.json`. Then run `npm ci && npm run build && npm audit`.
   The build must pass, and `npm audit` must report exactly the 7 findings listed in the
   risk acceptance.
3. **Site doc.** In `docs/site.md`, change "pins `postcss-selector-parser` to `7.1.6` to
   clear GHSA-rj75-hqrm-r3gf" to "pins `postcss-selector-parser` to `7.1.8` to clear
   GHSA-rj75-hqrm-r3gf and GHSA-67xj-gfww-g738". Change nothing else in the file.
4. **Runtime lock.** In `requirements.lock`, change exactly these lines:
   - `PyYAML==6.0.4 \` → `PyYAML==6.0.5 \`
   - `uvicorn==0.56.0 \` → `uvicorn==0.58.0 \`

   In `pyproject.toml`, change `"pyyaml==6.0.4"` → `"pyyaml==6.0.5"` and
   `"uvicorn==0.56.0"` → `"uvicorn==0.58.0"`. Run `python3 scripts/lock_hashes.py`. Only
   those two blocks may change in `requirements.lock`.
5. **Dev lock.** In `requirements-dev.lock`, change `Pygments==2.21.0 \` →
   `Pygments==2.21.1 \`. Run `python3 scripts/lock_hashes.py requirements-dev.lock`. Only
   that block may change.
6. **Dockerfile.** Replace the digest on line 2 with
   `sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0`. Keep the tag
   and the comment on line 1.
7. **Venv and audits.** `./.venv/bin/pip install --uploaded-prior-to P1D --require-hashes -r requirements.lock -r requirements-dev.lock`,
   then `./.venv/bin/pip check`,
   `./.venv/bin/pip-audit -r requirements.lock --disable-pip --no-deps` and
   `./.venv/bin/pip-audit -r requirements-dev.lock --disable-pip --no-deps`. All must be clean.
8. **Version.** `./.venv/bin/python scripts/bump_version.py patch` must apply `1.0.8` and
   touch only `app/__init__.py`, `frontend/package.json` and `frontend/package-lock.json`.
9. **Build and checks.** `cd frontend && npm ci && npm run build && npm run lint && npm test`.
   Stage `app/static/ui/`, then run `./.venv/bin/pytest` and
   `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest`. The hygiene and branding scans
   fail until the rebuilt bundle is staged.

## Contracts

N/A — no API shape, config key, DB or `frontend/src/api.ts` change. `GET /api/update`
reports `current: "1.0.8"` after the bump.

## Tests

No new tests. There is no new behaviour.

Existing tests that guard the change and must pass unchanged:

- `tests/test_supply_chain.py` — `test_pyproject_pins_match_lock`, `test_versions_agree`,
  `test_requirements_lock_is_fully_hashed`, `test_dev_lock_is_fully_hashed`,
  `test_dockerfile_base_images_pinned_by_digest`, `test_dev_lock_does_not_overlap_runtime_lock`.
- `tests/test_site.py::test_site_selector_parser_override_pinned` — accepts 7.1.8 (`>= 7.1.6`)
  and checks the lock resolves to it.
- `tests/test_config.py` and every test that loads `instances.yaml` — PyYAML 6.0.5 under
  `safe_load` / `safe_dump`.
- `tests/test_repo_hygiene.py`, `tests/test_frontend_tables.py`, `tests/test_container.py`.
- `frontend/` vitest suite, and lint under typescript-eslint 8.77.0.

## Invariants at risk

- **5. FastAPI owns credentials.** PyYAML parses `instances.yaml`, which holds instance
  names and URLs but no passwords (those live in the keyring). `safe_load` stays the only
  loader, and no call site changes.
- **6. `url_policy`.** No new outbound URL. httpx stays at 0.28.1.
- **7. Auth middleware.** No route change. uvicorn 0.57/0.58 change the server, not the
  ASGI app or its middleware. Both new behaviours are opt-in or need packages FilterHelm
  does not install, and the Dockerfile `CMD` sets neither flag.
- **8. Compiled frontend committed.** antd and Inter change the bundle. Step 9 rebuilds from
  a clean `npm ci` and commits `app/static/ui/`. `site/dist/` stays uncommitted.
- **9. `main` is production.** Work stays on the feature branch. The combined
  0053 + 0054 + 0055 merge redeploys 1.0.8.
- **1–4.** Not near. No backend code changes.

## Acceptance criteria

- [ ] Branch `feature/0055-security-refresh` descends from `a9a290a`.
- [ ] `git diff a9a290a...HEAD --stat` lists only files in Files.
- [ ] `frontend/package.json` changes only in `version`; `npm ls` shows antd 6.7.4,
      typescript-eslint 8.77.0, `@fontsource-variable/inter` 5.3.2, `@types/react` 19.3.4,
      and `semver` 6.3.2 under `@babel/core`.
- [ ] `frontend/package-lock.json` moves match Scope and the transitive table, plus the version bump.
- [ ] `cd frontend && npm audit` reports 0 vulnerabilities.
- [ ] `site/package.json` pins Inter 5.3.2, astro 7.4.14 and starlight 0.42.11, and overrides
      `postcss-selector-parser` to 7.1.8.
- [ ] `cd site && npm ci && npm run build` succeeds; `npm audit` reports exactly the 7
      `svgo`-chain findings.
- [ ] `requirements.lock` pins PyYAML 6.0.5 and uvicorn 0.58.0; `requirements-dev.lock`
      pins Pygments 2.21.1; no other block changes.
- [ ] `pyproject.toml` pins `pyyaml==6.0.5` and `uvicorn==0.58.0`.
- [ ] `Dockerfile` pins `python:3.14-slim-trixie@sha256:6d1ef73b…84d0`.
- [ ] Both `pip-audit` runs report no known vulnerabilities; `./.venv/bin/pip check` clean.
- [ ] `./.venv/bin/python -c "import app; print(app.__version__)"` prints `1.0.8`.
- [ ] `./.venv/bin/pytest` and `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest` green.
- [ ] `npm run build` + `npm run lint` + `npm test` clean after `npm ci`; `app/static/ui/` committed.
- [ ] Reviewer only: `podman build -t filterhelm:0055 .` succeeds. In the image,
      `python -c "import sys, yaml; from importlib.metadata import version as v; print(sys.version.split()[0], v('uvicorn'), yaml.__version__)"`
      prints `3.14.11 0.58.0 6.0.5`, and `dpkg-query -W passwd` shows `1:4.17.5-0+deb13u1`.
      The container starts and `GET /api/auth/status` answers 200.
- [ ] Reviewer only: a visual check of antd 6.7.4 on Instances, Domains and Settings shows no
      regressions.
