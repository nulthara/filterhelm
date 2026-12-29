# 0057 — Security refresh and release 1.0.9

Status: in-progress         <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0057-security-refresh-1-0-9
Base: feature/0056-ftl-restart-warnings, or `main` once 0056 has merged
Author: Claude (architect)
Date: 2026-12-29

## Problem

The restart warnings from plan 0056 need a release, and the user wants a security refresh
under the same version. A sweep on 2026-12-29 (UTC), four days after plan 0055, found no
new security fix to apply. One eligible patch remains, `antd` 6.7.5, which 0055 held back
because it was inside the 24-hour gate.

| Layer | Result on 2026-12-29 |
| --- | --- |
| `pip-audit`, runtime and dev locks | No known vulnerabilities |
| `frontend/` `npm audit` | 0 |
| `site/` `npm audit` | 7 (5 moderate, 2 high), the `svgo` chain accepted in 0055 |
| Base image `python:3.14-slim-trixie` | Tag still resolves to the pinned `6d1ef73b…`; no OS package is upgradable |
| GitHub Actions | No advisory affects any of the ten pinned actions |
| Pi-hole FTL | v6.9.1 is still the latest, reviewed in 0054 |

## Scope

In:
- `antd` 6.7.4 → 6.7.5 in `frontend/package-lock.json`, within the existing range.
- App version 1.0.8 → 1.0.9.
- Rebuilt `app/static/ui/`.
- This plan records the sweep and renews the `svgo` chain risk acceptance.

Out:
- Forcing `css-what`, `domutils`, or `css-select` past what `svgo` declares.
- `astro` 7.5.x and `@astrojs/starlight` 0.43. astro 7.5.3 still requires `svgo` ^4.1.0, so
  it does not clear the findings.
- Python upgrades. No pinned version has an advisory, and the held minors need their own
  plan.
- GitHub Actions bumps. Newer releases exist for `setup-python`, `setup-node`,
  `login-action`, and `sbom-action`, but no pinned version has an advisory.
- Major frontend tooling and Inter 6.
- Any `app/` or `frontend/src/` code change beyond the version field.
- Merging, tagging `v1.0.9`, and pushing the GitHub mirror. The user does these.

## Approach

Follow the AGENTS.md "Dependency updates" procedure. `antd` 6.7.5 was published on
2026-12-24 at 13:59 UTC, so it is past the 24-hour gate. Its declared dependencies match
6.7.4, and a lockfile dry run moved only `antd`. It contains bug fixes, mostly for Table, and no
security fix. Including it keeps the shipped bundle on the current patch.

**Risk acceptance, renewed.** The 7 `site/` findings come from `astro` → `svgo` 4.1.0,
which pins `css-select` ^6 and `css-what` ^7. No `svgo` release accepts the fixed versions.
`svgo` runs only at build time on SVGs authored in this repo, and nothing from it reaches
`site/dist/` or the app. Revisit when `svgo` moves to `css-select` 7.

Rejected:
- **Version bump only.** It is defensible, since nothing here fixes a vulnerability. The
  antd patch is low risk and would otherwise wait for the next release.
- **`npm audit fix --force` in `site/`.** It downgrades astro to 5.x.

## Files

- `frontend/package-lock.json` — `antd` move and version.
- `frontend/package.json` — `version` only.
- `app/__init__.py` — version, through `scripts/bump_version.py`.
- `app/static/ui/` — rebuilt bundle.
- `docs/plans/0057-security-refresh-1-0-9.md` — Status updates only.

## Steps

1. Run `cd frontend && npm ci && npm update antd`. `npm ls antd` must show 6.7.5.
   `package.json` must not change, and `antd` must be the only package that moves in the
   lock. Stop and report any other move.
2. Run `npm audit` in `frontend/`. It must report 0.
3. Run `./.venv/bin/python scripts/bump_version.py patch`. It must set `1.0.9` and touch
   only `app/__init__.py`, `frontend/package.json`, and `frontend/package-lock.json`.
4. Run `npm ci && npm run build && npm run lint && npm test` in `frontend/`. Stage
   `app/static/ui/`, then run `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest`.

Steps 1 and 2 need `registry.npmjs.org`. If the network fails, stop and report.

## Contracts

N/A — no API, config, or storage change. `GET /api/version` returns `1.0.9`.

## Tests

No new tests, because there is no new behavior. These existing tests guard the change:

- `tests/test_supply_chain.py::test_versions_agree` — the version fields match.
- `tests/test_frontend_tables.py` and `tests/test_repo_hygiene.py` — run on the new bundle.
- The `frontend/` vitest suite.

## Invariants at risk

- **8, compiled frontend is committed.** `antd` changes the bundle, so Step 4 rebuilds it
  from a clean `npm ci`.
- **9, `main` is production.** Work stays on the feature branch. Merging deploys 1.0.9.
- **1–7.** Not near. No backend behavior changes.

## Acceptance criteria

- [ ] `npm ls antd` shows 6.7.5, and `antd` is the only package moved in the lock.
- [ ] `cd frontend && npm audit` reports 0 vulnerabilities.
- [ ] `./.venv/bin/python -c "import app; print(app.__version__)"` prints `1.0.9`.
- [ ] `npm run build`, `npm run lint`, and `npm test` pass, and `app/static/ui/` is committed.
- [ ] `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest` is green.
- [ ] Reviewer only: Local DNS, Domains, and Settings show no visual regression.
- [ ] Reviewer only: `site/` `npm audit` still reports exactly the 7 accepted findings.
