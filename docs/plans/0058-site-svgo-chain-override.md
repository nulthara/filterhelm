# 0058 — Clear the docs site's svgo-chain advisories, refresh its Drift shot

Status: in-progress         <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0058-site-svgo-chain-override
Author: Claude (architect)
Date: 2026-12-29

## Problem

GitHub reports 9 open Dependabot alerts on `site/package-lock.json`, 2 of them high. All
come from `domutils` 3.2.2 and `css-what` 7.0.0, which `astro` pulls in through `svgo`
4.1.0. Plans 0055 and 0057 accepted them as build-time risk, because no `svgo` release
accepts the fixed versions. Those plans considered overriding `domutils` or `css-what`
under `css-select` 6. They did not consider moving `css-select` to 7.0.0, which declares
the fixed majors itself.

The landing page also still shows a v0.2.1 Drift screenshot. The README has a v1.0.8 one.

## Scope

In:
- Three `overrides` in `site/package.json`: `css-select` 7.0.0, `css-what` 8.1.0 and
  `domutils` 4.1.2.
- Regenerated `site/package-lock.json`.
- `site/src/assets/screenshots/drift.png` replaced with a byte-for-byte copy of
  `docs/screenshots/drift.png` (added by the user at approval).
- A test that pins the overrides, and the removal condition in `docs/site.md`.

Out:
- `astro`, `@astrojs/starlight`, and `svgo` upgrades. None clears the findings.
- Other site content, styling, and the other seven screenshots.
- The app, its frontend, and its version. The docs site is not part of a release.

## Approach

`css-select` 7.0.0 declares `css-what` ^8.0.0 and `domutils` ^4.0.2, so those two get
versions they expect. `svgo` is the only package that receives majors it does not declare:
it asks for `css-select` ^6 and `css-what` ^7.

A scratch copy on 2026-12-29 tested that mismatch:

| Check | Result |
| --- | --- |
| `npm audit` in `site/` | 0, down from 7 |
| `npm run build` | Passed, 7 pages |
| `site/dist/` against a build without the overrides | Identical |
| `svgo` run on 9 repo SVGs and one that exercises CSS selectors | Identical output |

`pagefind-ui.js` can differ between two builds of the same source, so a comparison may
need a second build.

All three versions are past the 24-hour gate and need Node 20.19 or later. Cloudflare
builds with Node 22.

The Drift image is 1637 × 773 with its metadata already stripped. It is copied without
resizing, because scaling blurs the text. The user accepted its size and its
`172.16.52.x` demo addresses, which the current site image also shows. The capture rules in
`docs/site.md` stay as they are for new shots.

Rejected:
- **Keep accepting the risk.** It is still defensible, since the code never ships. A
  working fix is better than 9 standing alerts that could hide a new one.
- **Dismiss the alerts in GitHub.** That hides them without changing the packages.
- **`npm audit fix --force`.** It downgrades astro to 5.x.

## Files

- `site/package.json` — three overrides.
- `site/package-lock.json` — regenerated.
- `site/src/assets/screenshots/drift.png` — v1.0.8 shot.
- `docs/site.md` — why the overrides exist and when to remove them.
- `tests/test_site.py` — guards the overrides.
- `docs/plans/0058-site-svgo-chain-override.md` — Status updates only.

## Steps

1. In `site/package.json`, add `"css-select": "7.0.0"`, `"css-what": "8.1.0"` and
   `"domutils": "4.1.2"` to `overrides`. Keep `postcss-selector-parser`. Run `npm install`
   in `site/`.
2. Check the lock diff. Only these may move: `css-select`, `css-what`, `domutils`,
   `dom-serializer`, `domelementtype`, `domhandler`, `entities`, and new `boolbase` and
   `nth-check` copies under `css-select`. Stop and report any other move.
3. Run `npm ci && npm run build && npm audit`. The audit must report 0.
4. In `docs/site.md`, after the `postcss-selector-parser` paragraph, add: "The
   `css-select`, `css-what` and `domutils` overrides clear advisories that reach the site
   through `astro` and `svgo` 4.1.0. Remove them once `svgo` depends on `css-select` 7 or
   later, then reinstall, build, and require `npm audit` to report 0 vulnerabilities."
5. Add the test below.
6. Run `cp docs/screenshots/drift.png site/src/assets/screenshots/drift.png`, then rebuild
   the site. Do not re-encode the image.

## Contracts

N/A — no API, config, or storage change.

## Tests

- `tests/test_site.py::test_site_svgo_chain_overrides_pinned` — each of the three
  overrides is at least `css-select` 7.0.0, `css-what` 8.1.0 and `domutils` 4.1.0, and
  the lock's `node_modules/<name>` entry resolves to the override's version.

## Invariants at risk

- **8, build outputs.** `site/dist/` stays uncommitted. `app/static/ui/` is untouched.
- **1–7 and 9.** Not near. No app code changes, and the forge deploy still runs only from
  `main`.

## Acceptance criteria

- [ ] `cd site && npm ci && npm run build` passes, and `npm audit` reports 0.
- [ ] The lock diff contains only the packages listed in Step 2.
- [ ] `FILTERHELM_REQUIRE_DENYLIST=1 ./.venv/bin/pytest` is green.
- [ ] `cmp docs/screenshots/drift.png site/src/assets/screenshots/drift.png` reports no
      difference.
- [ ] Reviewer only: `site/dist/` matches a build of `main`, except for the Drift image,
      the landing page that references it, and possibly `pagefind-ui.js`.
- [ ] Reviewer only: the landing page and its enlarged screenshot look right at desktop
      width and at 375 px.
- [ ] After the GitHub push: the Cloudflare build passes, the live site loads, and the 9
      Dependabot alerts close.
