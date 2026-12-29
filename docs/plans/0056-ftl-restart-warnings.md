# 0056 — Warn when a CNAME or Settings write restarts DNS

Status: in-review         <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0056-ftl-restart-warnings
Author: Claude (architect)
Date: 2026-12-29

## Problem

Every CNAME write and most managed Settings changes make Pi-hole restart FTL, so that
instance stops answering DNS for a few seconds. The confirmations for those writes do not
say so. Only the Restart DNS dialog does. `safety-model.mdx` promises that FTL never
restarts without an explicit, confirmed action, but the operator cannot confirm a restart
they were not told about. Plan 0054 documented the restart and left these dialogs alone.
This plan reverses that one decision.

## Scope

In:
- A restart warning in the four CNAME confirmations: add/edit/copy, single delete, bulk
  remove, and edit everywhere.
- A restart warning in the Settings confirmation, shown only when a reviewed change
  restarts FTL.
- Matching lines in `docs/design.md` and the public safety page.

Out:
- Backend changes. No request, response, or write behavior changes.
- Batching CNAME writes to reduce restarts.
- Sending `?restart=false` to Pi-hole.
- Warnings on A/AAAA host records. `dns.hosts` does not restart FTL.
- The Restart DNS dialog text.
- `README.md`. PR #69 is editing it, and its Status paragraph already names the triggers.
- Version bump or release.

## Approach

Put the wording and the Settings rule in one small module, `frontend/src/ftlRestart.ts`.
The pages render its text in an AntD `Alert` or in the existing `Popconfirm` description.
Vitest covers the module without rendering a page.

The restart rule comes from FTL v6.9.1:

| Key | Restarts FTL | Source |
| --- | --- | --- |
| `dns.cnameRecords` | Always | `FLAG_RESTART_FTL` in `src/config/config.c` |
| `dns.upstreams` | Always | Same |
| `dns.queryLogging` | Always | Same |
| `dns.revServers` | Always | Same |
| `misc.privacylevel` | Only when lowered | `privacy_level_decreased` in `src/api/config.c` |
| `dns.hosts` | Never | No flag |

The bulk and edit texts say DNS "may restart more than once". Bulk remove sends one delete
per alias, and an edit sends a delete and then an add.

The text says a pause timer is "cancelled". That holds on every FTL 6.x version. FTL 6.9.1
and later resume blocking after the restart, and earlier versions leave it off.

Rejected:
- **Return a `restarts_ftl` flag from the diff endpoint.** It changes an API contract to
  carry a rule the frontend can derive from `key`, `before`, and `after`.
- **Always warn in Settings.** Raising the privacy level does not restart FTL, and a
  warning that is sometimes wrong gets ignored.
- **Leave it to the docs.** Operators read the dialog, not the docs, when they confirm.

## Files

- `frontend/src/ftlRestart.ts` — new; warning text and the Settings restart rule.
- `frontend/src/ftlRestart.test.ts` — new; tests for that module.
- `frontend/src/pages/DNSCnamesTab.tsx` — warning in four confirmations.
- `frontend/src/pages/SettingsPage.tsx` — conditional warning in the confirm modal.
- `app/static/ui/` — rebuilt frontend.
- `docs/design.md` — §5.2 and §5.4, one bullet each.
- `site/src/content/docs/understand/safety-model.mdx` — names the writes that restart FTL.
- `docs/plans/0056-ftl-restart-warnings.md` — Status updates only.

## Steps

1. Create `frontend/src/ftlRestart.ts` with these exports:

   ```ts
   import type { Change } from './api'

   const RESTART_KEYS = new Set(['dns.upstreams', 'dns.queryLogging', 'dns.revServers'])

   export function settingsRestartDNS(changes: Change[]): boolean {
     return changes.some(({ key, before, after }) => {
       if (RESTART_KEYS.has(key)) return true
       return key === 'misc.privacylevel'
         && typeof before === 'number' && typeof after === 'number' && after < before
     })
   }

   export function restartWarning(instance: string, repeated = false): string {
     const restart = repeated
       ? `DNS on ${instance} restarts and may restart more than once. It stops answering queries for a few seconds each time`
       : `DNS on ${instance} restarts. It stops answering queries for a few seconds`
     return `${restart}, and any blocking pause timer is cancelled.`
   }

   export const RESTART_WARNING_EACH =
     'DNS restarts on each instance as it is changed, and may restart more than once. That instance stops answering queries for a few seconds each time, and any blocking pause timer is cancelled.'
   ```

2. In `DNSCnamesTab.tsx`, update `save()`. Wrap the existing `content` string in a
   `<div>` with a `Typography.Paragraph`, then add
   `<Alert type="warning" showIcon message={restartWarning(values.instance, Boolean(editing))} />`.
   Keep the existing change text unchanged. This dialog also serves **Copy here**.
3. In the delete `Popconfirm`, change `description` to a fragment that holds the existing
   sentence and then `restartWarning(instance)` in its own `<div>`.
4. In `applyBulk()`, add `<Alert className="safety-alert" type="warning" showIcon message={RESTART_WARNING_EACH} />`
   after the "Changes apply sequentially" paragraph.
5. In `reviewEverywhere()`, add the same `Alert` after the "Changes apply one instance at a
   time." paragraph. The "no changes" and "blocked" paths show no warning, because they
   write nothing.
6. In `SettingsPage.tsx`, add this above the diff `Table` in the confirm `Modal`:

   ```tsx
   {selected && settingsRestartDNS(changes) ? (
     <Alert className="safety-alert" type="warning" showIcon message={restartWarning(selected)} />
   ) : null}
   ```

7. In `docs/design.md`, add to §5.2: "CNAME confirmations warn that the write restarts DNS
   on that instance." Add to §5.4: "The confirmation warns when a change restarts DNS:
   upstreams, query logging, conditional forwarding, or a lower privacy level."
8. In `safety-model.mdx`, add after the sentence that ends "without an explicit, confirmed
   action.": "CNAME changes and some settings changes make Pi-hole restart FTL. The
   confirmation says so before you apply them."
9. Run the frontend checks, rebuild, and stage `app/static/ui/`.

## Contracts

N/A — no API, config, or storage change. `settingsRestartDNS` reads the existing `Change`
type from `frontend/src/api.ts`.

## Tests

In `frontend/src/ftlRestart.test.ts`:

- `settingsRestartDNS` returns true for each of `dns.upstreams`, `dns.queryLogging`, and
  `dns.revServers`.
- It returns true when `misc.privacylevel` goes from 2 to 1, and false from 1 to 2.
- It returns false for a privacy level whose `before` is null, and for an empty list.
- It returns true when a raised privacy level is combined with an upstream change.
- `restartWarning('office')` names the instance and omits "more than once".
- `restartWarning('office', true)` includes "more than once".

No backend test changes, because backend behavior does not change.

## Invariants at risk

- **1, one instance at a time.** Untouched. The bulk and everywhere loops keep their order.
- **2, diff before write.** Strengthened. Every existing diff stays, and the confirmation
  also states the side effect.
- **4, no background scheduler.** Untouched. The warning is static text, with no timer or
  automatic re-pause.
- **8, compiled frontend is committed.** `app/static/ui/` is rebuilt and committed.

## Acceptance criteria

- [ ] Adding, copying, and deleting a CNAME each show a warning that names the instance.
- [ ] Editing a CNAME shows the "may restart more than once" text.
- [ ] Bulk remove and edit everywhere show the per-instance warning.
- [ ] Settings shows the warning for an upstream, query logging, or conditional forwarding
      change, and for a lowered privacy level.
- [ ] Settings shows no warning when the only change raises the privacy level.
- [ ] A/AAAA host record confirmations are unchanged.
- [ ] The warning is readable in light and dark themes and at 375 px width.
- [ ] `npm run build`, `npm run lint`, and `npm test` pass, and `app/static/ui/` is committed.
- [ ] `cd site && npm ci && npm run build` passes, and `npm audit` is reviewed.
- [ ] `./.venv/bin/pytest` is green with the rebuilt bundle staged.
