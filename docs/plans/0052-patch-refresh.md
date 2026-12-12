# 0052 — Patch refresh, base image 3.14.11, release 1.0.7

Status: in-progress            <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0052-patch-refresh
Author: Claude (architect)
Date: 2026-12-12

## Problem

Patch releases have landed since plan 0051 for antd, typescript-eslint, the Inter font
package, uvicorn, idna and the Python base image. Each bump also pulls in transitive
updates, and this plan records those so the lock diffs are reviewable. A sweep on
2026-12-12 also found a new moderate advisory chain in `site/` that has no upstream fix.

Audit results:

| Layer | Result |
| --- | --- |
| `pip-audit` runtime + dev locks | No known vulnerabilities |
| `frontend/` `npm audit` | 0 |
| `site/` `npm audit` | 6 moderate, all from `css-what` 7.0.0 (see css-what risk acceptance) |
| Base image `python:3.14-slim-trixie` | Tag moved `f57c4c23…` → `03d49e06…` (built 2026-12-08). CPython 3.14.10 → 3.14.11 |
| Pi-hole | No release since 0051 (FTL v6.9, Core v6.6, docker-pi-hole 2026.11.0) |

## Scope

In:
- Frontend lockfile: `antd` 6.7.2 → 6.7.3, `typescript-eslint` 8.74.0 → 8.75.0,
  `@fontsource-variable/inter` 5.3.0 → 5.3.1, plus the transitive moves listed in Approach.
  All within existing `package.json` ranges. Rebuild `app/static/ui/`.
- Site: `@fontsource-variable/inter` pin 5.3.0 → 5.3.1.
- Runtime lock: `uvicorn` 0.55.0 → 0.56.0, `idna` 3.20 → 3.22. Matching `pyproject.toml`
  pin for uvicorn.
- Dockerfile base digest `f57c4c23…` → `03d49e06…`.
- Record the `css-what` risk acceptance in this plan.
- Bump the app version to 1.0.7.

Out:
- Python minors held since 0049: fastapi 0.168, starlette 1.10, httpx 0.29, pydantic 2.14
  (with pydantic_core 2.50), cryptography 51, more-itertools 11.2, pycparser 3.12. These
  need a dedicated plan, because httpx sits under `url_policy` and fastapi has moved 27 minors.
- `astro` 7.5.x. It moves the site to Vite `^8.4.2` and does not fix the css-what chain.
- `@astrojs/starlight` 0.43 (0.x minor, breaking by convention).
- Major frontend tooling (ESLint 10, Vite 8, TypeScript 7, `@vitejs/plugin-react` 6,
  `globals` 17, `eslint-plugin-react-refresh` 0.5).
- An `overrides` entry forcing `css-what` 8.1.0. See risk acceptance.
- Contributor docs, toolchain pins, or any new document.
- GitHub Actions bumps. No advisories.
- Any `app/` or `frontend/src/` code change.
- Tagging `v1.0.7` and pushing the GitHub mirror. The user does these.

## Approach

Follow the AGENTS.md "Dependency updates" procedure, as in 0049–0051.

| Target | Published (UTC) | Notes |
| --- | --- | --- |
| antd 6.7.3 | 2026-12-07 08:36 | patch, ships in the bundle |
| typescript-eslint 8.75.0 | 2026-12-07 17:06 | dev only |
| @fontsource-variable/inter 5.3.1 | 2026-12-06 13:22 | font files ship in the bundle and the site |
| uvicorn 0.56.0 | 2026-12-07 13:56 | adds opt-in `--limit-connection-max-age` (off by default), HTTP/2 truncation and shutdown fixes; deps unchanged (`click>=7.0`, `h11>=0.8`) |
| idna 3.22 | 2026-12-10 23:00 | Bidi rule on every label, malformed-input handling; transitive via httpx and anyio |
| base image `03d49e06…` | built 2026-12-08 22:15 | CPython 3.14.11 |

### Transitive moves captured

A scratch dry-run of the Step 1 `npm update` changed `frontend/package-lock.json` as below,
left `frontend/package.json` byte-identical, and reported `npm audit` 0.

| Package | From → To | Pulled by |
| --- | --- | --- |
| `@ant-design/cssinjs-utils` | 2.1.2 → 2.1.3 | antd |
| `@rc-component/drawer` | 1.4.3 → 1.4.4 | antd |
| `@rc-component/dropdown` | 2.0.1 → 2.0.2 | antd |
| `@rc-component/image` | 1.10.0 → 1.10.1 | antd |
| `@rc-component/input` | 1.4.1 → 1.4.2 | antd |
| `@rc-component/input-number` | 1.8.0 → 1.8.1 | antd |
| `@rc-component/listy` | 1.4.0 → 1.5.0 | antd (only minor move) |
| `@rc-component/menu` | 1.6.2 → 1.6.3 | antd |
| `@rc-component/mutate-observer` | 2.0.1 → 2.0.2 | antd |
| `@rc-component/rate` | 1.0.1 → 1.0.2 | antd |
| `@rc-component/select` | 1.12.0 → 1.12.1 | antd |
| `@rc-component/slider` | 1.2.1 → 1.2.2 | antd |
| `@rc-component/steps` | 1.2.3 → 1.2.5 | antd |
| `@rc-component/switch` | 1.0.3 → 1.0.4 | antd |
| `@rc-component/table` | 1.12.0 → 1.12.1 | antd |
| `@rc-component/tooltip` | 1.5.2 → 1.5.3 | antd |
| `@rc-component/tour` | 2.4.0 → 2.4.1 | antd |
| `@typescript-eslint/*` (10 packages: `eslint-plugin`, `parser`, `project-service`, `scope-manager`, `tsconfig-utils`, `type-utils`, `types`, `typescript-estree`, `utils`, `visitor-keys`) | 8.74.0 → 8.75.0 | typescript-eslint |
| `minimatch` (under typescript-estree) | 11.0.10 → 11.0.12 | typescript-eslint |
| `brace-expansion` (under typescript-estree) | 5.1.2 → 5.1.4 | minimatch |

The site dry-run changed only `@fontsource-variable/inter` in `site/package-lock.json`.
The runtime lock gains no new package; uvicorn and idna keep their dependency sets.

### css-what risk acceptance

GHSA-4x64-245j-54h4, GHSA-2xp8-p559-r942 and GHSA-9j36-46c5-8qff affect `css-what`
2.0.0–8.0.0 and are fixed in 8.1.0. The site reaches `css-what` 7.0.0 only through
`astro` 7.4.14 → `svgo` 4.1.0 → `css-select` 6.0.0. `npm audit` counts the chain six times.

- `svgo` 4.1.0 is the latest release and still requires `css-what` `^7.0.0`.
- `css-select` 7.0.0 accepts `css-what` `^8`, but `svgo` pins `css-select` `^6`.
- `npm audit fix --force` would downgrade astro to 5.x.
- `svgo` runs at `astro build` time on SVGs authored in this repo (`site/src/assets/`).
  No user input reaches it, and nothing from it runs in `site/dist/` or the app.
- An `overrides` entry would hand `svgo` a major version of `css-what` it does not declare.

The risk is accepted as build-time only. Revisit when `svgo` accepts `css-what` 8.1.0 or
astro drops it. After this plan, `npm audit` in `site/` still reports these 6 findings.

Rejected alternatives:
- `npm audit fix` instead of a named `npm update`. A named update keeps the lock diff
  reviewable against the table above.
- Holding uvicorn at 0.55. 0.56 adds only an opt-in flag and bug fixes, and FilterHelm
  starts uvicorn without the new flag.

## Files

- `frontend/package-lock.json` — antd, typescript-eslint, Inter and the transitive moves above.
- `frontend/package.json` — `version` only (Step 7).
- `site/package.json` — Inter pin.
- `site/package-lock.json` — regenerated.
- `requirements.lock` — uvicorn and idna pins; regenerated hashes for those blocks.
- `pyproject.toml` — uvicorn pin.
- `Dockerfile` — base image digest.
- `docs/plans/0052-patch-refresh.md` — status updates.
- Version files touched by `scripts/bump_version.py patch` (`app/__init__.py`,
  `frontend/package.json`, `frontend/package-lock.json`, as in 0050 and 0051).
- `app/static/ui/` — rebuilt bundle.

## Steps

0. **Network.** `npm` and `scripts/lock_hashes.py` need `registry.npmjs.org` and `pypi.org`.
   If a network step fails, stop and report.
1. **Frontend deps.** `cd frontend && npm update antd typescript-eslint @fontsource-variable/inter`.
   `npm ls antd typescript-eslint @fontsource-variable/inter` must show 6.7.3, 8.75.0 and
   5.3.1. `npm audit` must report 0 vulnerabilities. `frontend/package.json` must not change
   in this step. The lock diff must match the transitive table in Approach. Stop on any
   other package move.
2. **Site.** In `site/package.json`, set `"@fontsource-variable/inter": "5.3.1"`. Leave
   `astro`, `@astrojs/starlight` and the existing `overrides` block unchanged. Run
   `cd site && npm install && npm run build && npm audit`. The build must pass.
   `npm audit` must report exactly the 6 moderate `css-what` chain findings and nothing
   else. Only the Inter entry may change in `site/package-lock.json`.
3. **Runtime lock.** In `requirements.lock`, change exactly these lines:
   - `idna==3.20 \` → `idna==3.22 \`
   - `uvicorn==0.55.0 \` → `uvicorn==0.56.0 \`

   In `pyproject.toml`, change `"uvicorn==0.55.0"` → `"uvicorn==0.56.0"`. Run
   `python3 scripts/lock_hashes.py`. Only those two blocks may change in `requirements.lock`.
4. **Dockerfile.** Replace the digest on line 2 with
   `sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e`. Keep the tag.
5. **Venv.** `./.venv/bin/pip install --uploaded-prior-to P1D --require-hashes -r requirements.lock -r requirements-dev.lock`,
   then `./.venv/bin/pip check` and both
   `pip-audit -r requirements.lock --disable-pip --no-deps` and
   `pip-audit -r requirements-dev.lock --disable-pip --no-deps`.
6. **Checks.** `cd frontend && npm run build && npm run lint && npm test`, then
   `./.venv/bin/pytest`. Commit the rebuilt `app/static/ui/`.
7. **Version.** `./.venv/bin/python scripts/bump_version.py patch` must apply `1.0.7` and
   touch only its version files. Re-run `npm run build` if the bump changes bundle output,
   and commit `app/static/ui/`.

## Contracts

N/A — no API shape, config key, DB, or `frontend/src/api.ts` change. `GET /api/update`
reports `current: "1.0.7"` after the bump.

## Tests

No new tests. There is no new behaviour.

Existing tests that guard the change and must pass unchanged:

- `tests/test_supply_chain.py` — `test_pyproject_pins_match_lock`, `test_versions_agree`,
  `test_requirements_lock_is_fully_hashed`, `test_dev_lock_is_fully_hashed`,
  `test_dockerfile_base_images_pinned_by_digest`, `test_dev_lock_does_not_overlap_runtime_lock`.
- `tests/test_url_policy.py` and `tests/test_pihole_client.py` — hostname handling under idna 3.22.
- `tests/test_repo_hygiene.py`, `tests/test_frontend_tables.py`, `tests/test_container.py`.
- `frontend/` vitest suite, and lint under typescript-eslint 8.75.0.

## Invariants at risk

- **6. `url_policy`.** idna changes how httpx encodes hostnames. No new outbound URL, httpx
  stays at 0.28.1, and the `url_policy` tests must pass unchanged.
- **7. Auth middleware.** No route change. uvicorn 0.56 changes the server, not the ASGI app
  or its middleware. The new flag is off by default and the Dockerfile `CMD` does not set it.
- **8. Compiled frontend committed.** antd and Inter change the bundle. Steps 6 and 7 rebuild
  and commit `app/static/ui/`. `site/dist/` stays uncommitted.
- **9. `main` is production.** Work stays on the feature branch. The merge redeploys 1.0.7.
- **1–5.** Not near. No backend code changes.

## Acceptance criteria

- [ ] `git diff main --stat` lists only files in Files.
- [ ] `frontend/package.json` changes only in `version`; `npm ls` shows antd 6.7.3,
      typescript-eslint 8.75.0, `@fontsource-variable/inter` 5.3.1.
- [ ] `frontend/package-lock.json` package moves match the transitive table, plus the version bump.
- [ ] `cd frontend && npm audit` reports 0 vulnerabilities.
- [ ] `site/package.json` pins Inter 5.3.1, astro 7.4.14 and starlight 0.42.11; `overrides` unchanged.
- [ ] `cd site && npm ci && npm run build` succeeds; `npm audit` reports only the 6 `css-what` chain findings.
- [ ] `requirements.lock` pins idna 3.22 and uvicorn 0.56.0; no other block changes.
- [ ] `pyproject.toml` pins `uvicorn==0.56.0`.
- [ ] `Dockerfile` pins `python:3.14-slim-trixie@sha256:03d49e06…ae2e`.
- [ ] Both `pip-audit` runs report no known vulnerabilities; `./.venv/bin/pip check` clean.
- [ ] `./.venv/bin/python -c "import app; print(app.__version__)"` prints `1.0.7`.
- [ ] `./.venv/bin/pytest` and `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest` green.
- [ ] `npm run build` + `npm run lint` + `npm test` clean; `app/static/ui/` committed.
- [ ] Reviewer only: `podman build -t filterhelm:0052 .` succeeds. In the image,
      `python -c "import sys; from importlib.metadata import version as v; print(sys.version.split()[0], v('uvicorn'), v('idna'))"`
      prints `3.14.11 0.56.0 3.22`. The container starts and `GET /api/auth/status` answers 200.
- [ ] Reviewer only: in the built image, `apt list --upgradable` output is recorded in the PR
      description. Note whether DSA-6657-1 (libzstd) and DSA-6661-1 (shadow), pending in 0051,
      are now included.
- [ ] Reviewer only: a visual check of antd 6.7.3 on Instances, Domains and Settings shows no
      regressions.
