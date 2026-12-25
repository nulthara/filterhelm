# 0054 — Pi-hole FTL 6.9.1 / Core 6.7 review, timed-pause restart note

Status: in-progress         <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0054-ftl-6-9-1-compat
Base: origin/feature/0053-apply-value-everywhere @ f9158a6 (not main; see Approach)
Author: Claude (architect)
Date: 2026-12-24

## Problem

Pi-hole shipped FTL v6.9.1, Core v6.7, Web v6.6.2 and Docker 2026.12.0 on 2026-12-20. The
release fixes 21 advisories and backports one behaviour change from FTL `development`. A
timed disable of blocking now lives in FTL's memory only, so any FTL restart ends it and
blocking resumes. FilterHelm restarts FTL in three places: the Restart DNS action, a
Settings apply that changes `dns.upstreams`, `dns.revServers` or `dns.queryLogging`, and
every CNAME write. A user who pauses blocking for 5 minutes and then edits a CNAME gets
blocking back seconds later, and nothing in FilterHelm says so. Before 6.9.1 the same
restart left blocking off until resumed. No FilterHelm request or response breaks, so the
fix is copy and documentation.

### FTL v6.9.1 / Core v6.7 / Web v6.6.2 compatibility review

Release notes plus the `v6.9...v6.9.1` diff of `src/api/` and the OpenAPI specs, checked
against `app/pihole_client.py` and its callers.

| Pi-hole change | FilterHelm impact |
| --- | --- |
| Version 6.9.1 | None. `_version_info` checks only `SUPPORTED_FTL_MAJOR = 6` |
| Timed disable kept in memory; a restart ends it (#3198, #3375) | **Pause ends early on restart.** Documented in this plan |
| `POST /api/dns/blocking` with a timer flips `dns.blocking.active` when it already equals the requested mode | None. Request body and `{blocking, timer}` reply are unchanged. Pausing an indefinitely paused instance for N seconds still resumes blocking after N seconds, as before |
| `dns.blocking.active` shows the configured value, `GET /api/dns/blocking` the effective one | None. FilterHelm reads only `/api/dns/blocking`. `dns.blocking.active` is not in `MANAGED_FIELDS` or drift |
| Indefinite disable (no timer) | None. `set_blockingstatus` still writes `pihole.toml`, so it survives restarts |
| Disabling blocking keeps the DNS cache (#3344) | None |
| Request bodies nested past the worker stack crash FTL (GHSA-x9cg-8x46-m9cp) | None. FilterHelm payloads nest at most three levels (`{"config": {"dns": {...}}}`) |
| Session IDs, CSRF tokens and hashes no longer logged under `debug.api` | Fix helps. FilterHelm's app-password sessions no longer reach `FTL.log` |
| Login racing a password change refused with 401 | None. FilterHelm never changes passwords. The concurrent-login 401 rule already sequences calls per instance |
| 2FA lockout after ten invalid codes | None. App-password logins skip TOTP |
| Teleporter import refused under `misc.readOnly` | None. FilterHelm only downloads Teleporter archives |
| `GET /api/config` built under the config lock (#3366) | Fix helps. No behaviour change |
| `list.c` 400 replies mask the SID in the hint | None. FilterHelm always sends `type` |
| Core v6.7 (`pihole -up`, `gravity.sh`, SysV capabilities, `pihole status` during a timed disable) | None. Host-side only |
| Web v6.6.2 (HTML escaping in footer and leases table) | None. FilterHelm does not embed the Pi-hole web UI |

Self-hosters should upgrade to Docker 2026.12.0, or FTL v6.9.1 with Core v6.7, for the
advisories. That is their action, not FilterHelm's.

FTL `FLAG_RESTART_FTL` in `src/config/config.c` at v6.9.1 covers `dns.upstreams`,
`dns.revServers`, `dns.queryLogging` and `dns.cnameRecords`. `dns.hosts` and
`misc.privacylevel` carry no restart flag, but lowering `misc.privacylevel` restarts FTL
through `privacy_level_decreased` in `api_config_patch`. `api_action_restartDNS` calls
`restart_ftl`.

## Scope

In:
- Restart DNS confirmation text in `InstancesPage.tsx` says a timed pause ends.
- `docs/design.md` § Blocking status gains the restart rule.
- `README.md` **Status.** paragraph gains the restart rule.
- Site `reference/pages.mdx` Status row gains one short sentence.
- Rebuild and commit `app/static/ui/`.
- This plan records the compatibility review above.

Out:
- Version bump or release. The copy ships with the next release.
- Any backend change. No request, response or parser changes.
- Warning text on the Settings or CNAME confirmations. The docs name both triggers.
  Revisit if users report surprise.
- Version-conditional copy that reads the instance's FTL version. The static text covers
  both behaviours in one sentence.
- Dependency, base-image or advisory sweep. Plan 0052 ran the last one.
- Any change to 0053's code or plan.

## Approach

Document the behaviour where the user meets it. Restart DNS is the one action whose only
effect is a restart, so its confirmation carries the note. Settings applies and CNAME
writes restart FTL as a side effect, so the docs name them rather than adding warnings to
four more dialogs.

The copy must hold on both sides of 6.9.1, because FilterHelm supports all FTL 6.x. On
6.9.1 and later a restart resumes blocking. Earlier it left blocking off. The text says
both.

Rejected:
- **Re-apply the pause after a restart.** FilterHelm would have to remember the pause and
  re-send it, which is a timer that writes. That breaks invariant 4.
- **Read the instance's FTL version and tailor the copy.** It adds a version comparison to
  a confirmation dialog for little gain.
- **No change.** The behaviour is invisible until it bites, and 0053 adds more CNAME
  write paths.

### Base branch

The user chose to build on `origin/feature/0053-apply-value-everywhere` at `f9158a6`. That
branch carries 7 commits of DNS reconcile hardening past `main` with no open PR. 0054
merges only after 0053's final PR lands, then rebases on `origin/main`. `/handoff` must cut
`feature/0054-ftl-6-9-1-compat` from that commit, not from `main`.

The 0054 diff touches no file that those 7 commits touch (`app/pihole_client.py`,
`app/routes/api.py`, `tests/test_api.py`, the 0053 plan), so the rebase should be clean.

## Files

- `frontend/src/pages/InstancesPage.tsx` — Restart DNS confirmation `content` text.
- `app/static/ui/` — rebuilt frontend.
- `docs/design.md` — § 5.1 **Blocking status** bullet.
- `README.md` — **Status.** paragraph under Page behavior.
- `site/src/content/docs/reference/pages.mdx` — Status row of the Pages table.
- `docs/plans/0054-ftl-6-9-1-compat.md` — this plan; Status updates only.

## Steps

1. In `frontend/src/pages/InstancesPage.tsx`, in the `restart_dns` entry of the actions
   map, replace `content` with:

   ```ts
   content: (name) => `FTL restarts and ${name} stops answering DNS queries for a few seconds. Clients that use only this resolver will see failed lookups until it is back. A timed pause on ${name} ends. FTL 6.9.1 and later resume blocking, and older versions keep blocking off until you resume it.`,
   ```

   Change nothing else in the map.

2. In `docs/design.md`, under **Blocking status**, append after the "Group changes run one
   instance at a time…" bullet:

   ```markdown
   - A timed pause ends if FTL restarts. FTL 6.9.1 and later keep the pause in memory and
     resume blocking. Earlier versions leave blocking off until it is resumed.
   - Restart DNS restarts FTL. So does a Settings apply that changes upstreams, conditional
     forwarding or query logging, a lower privacy level, and every CNAME write.
   - An indefinite pause is stored in `dns.blocking.active` and survives restarts.
   ```

3. In `README.md`, replace the **Status.** paragraph with:

   ```markdown
   **Status.** Pauses blocking on one instance or several for 10 seconds, 30 seconds,
   5 minutes, or indefinitely, and resumes it at any time. Multi-instance changes run one
   instance at a time. If some instances fail, the page reports which ones and keeps the
   successful changes. A timed pause ends if FTL restarts, and Restart DNS, CNAME writes and
   some Settings changes all restart it. FTL 6.9.1 and later then resume blocking. Earlier
   versions leave it off until you resume it.
   ```

4. In `site/src/content/docs/reference/pages.mdx`, replace the Status row with:

   ```markdown
   | Status | See blocking state per instance, pause blocking, or resume it. Changes to several instances run one instance at a time and report partial failures. A timed pause ends early if FTL restarts, for example after Restart DNS, a CNAME change, or a DNS settings change. |
   ```

5. Run `cd frontend && npm run build && npm run lint && npm test`. Commit `app/static/ui/`.

6. Run `cd site && npm ci && npm run build && npm audit`. Do not commit `site/dist/`.

## Contracts

N/A — copy and documentation only. No API, config key or DB change.

## Tests

- No new backend test. No backend code changes.
- No new frontend test. The change is one string in a static map, and no existing test
  asserts confirmation copy (`grep -rn "stops answering" frontend/src` finds only
  `InstancesPage.tsx`).
- `./.venv/bin/pytest` stays green. The hygiene and branding scans read
  `app/static/ui/`, so they pass only once the rebuilt bundle is committed.

## Invariants at risk

1. **One instance mutated at a time** — untouched. No mutation path changes.
2. **Diff before write** — untouched.
3. **Gravity gated behind real changes** — untouched.
4. **No background scheduler** — near. The rejected re-apply option would add a timer
   that writes. This plan only documents the behaviour, so nothing re-sends a pause.
5. **Credentials stay in FastAPI** — untouched. The new copy interpolates only the
   instance `name` the page already shows.
6. **Outbound requests through `url_policy`** — untouched.
7. **Routes behind auth** — untouched.
8. **Compiled frontend committed** — near. Step 5 rebuilds and commits `app/static/ui/`.
   `site/dist/` is not committed.
9. **`main` is production** — near. The branch sits on unmerged 0053 work, so it merges
   only after 0053's final PR, rebased on `origin/main`.

## Acceptance criteria

- [ ] Branch `feature/0054-ftl-6-9-1-compat` descends from `f9158a6`.
- [ ] `git diff f9158a6...HEAD --stat` lists only the Files above.
- [ ] Opening Instances → Service → Restart DNS shows the new sentence with the instance
      name interpolated twice.
- [ ] `docs/design.md`, `README.md` and `pages.mdx` contain the text from Steps 2–4.
- [ ] `./.venv/bin/pytest` green, including hygiene and branding scans.
- [ ] `npm run build`, `npm run lint`, `npm test` clean; `app/static/ui/` committed.
- [ ] `cd site && npm ci && npm run build` succeeds; `npm audit` reports 0.
- [ ] Manual, after the user upgrades lab-pihole to Docker 2026.12.0: pause blocking for
      5 minutes on Status, run Restart DNS, reload Status, and see blocking active with no
      timer.
