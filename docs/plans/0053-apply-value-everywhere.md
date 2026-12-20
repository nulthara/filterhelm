# 0053 — Apply one instance's value everywhere, and edit DNS everywhere

Status: in-progress           <!-- draft | approved | in-progress | in-review | shipped -->
Branch: feature/0053-apply-value-everywhere
Author: Kyrnveil
Date: 2026-12-03

## Problem

Five pages flag a row as **Conflict** when instances disagree: Local DNS, CNAME, Block
Lists, Domains, and Groups. On Local DNS and CNAME the user resolves a conflict by editing
each disagreeing instance by hand, or by deleting one record and using **Copy here** on the
blank cell. Neither lets the user say "this instance has it right; make the others match."
The same gap exists for a plain change. Moving a hostname to a new IP across four Pi-holes
takes four Edit dialogs and four confirmations. On Block Lists, Domains, and Groups a
conflict only means the enabled switch differs, so the fix is one toggle per instance. That
is cheaper, but it is still one action per instance.

## Scope

In:
- **Use on other instances** on Local DNS, CNAME, Block Lists, Domains, and Groups. The user
  picks one instance's cell in a non-consistent row. FilterHelm makes the chosen other
  instances match it.
- **Edit everywhere** on Local DNS and CNAME. One dialog sets a hostname's new
  address(es), or a CNAME's new target and TTL. Each selected instance is updated in turn.
- New backend endpoint `PUT /api/dns/records/hostname`. It sets one hostname's A/AAAA
  records on one instance to an exact address set, diffed server-side against fresh state.
- A new pure frontend module, `frontend/src/propagate.ts`, for planning and the sequential
  per-instance run.
- A server-side no-op check on `PATCH /api/adlists/{instance}`, `/api/domains/{instance}`,
  and `/api/groups/{instance}`. A request that changes nothing writes nothing, audits
  nothing, and marks no gravity pending.
- Product-rule and public-doc updates for the new actions.

Out:
- Renaming a hostname or alias everywhere. The hostname is the row key and stays fixed.
- Propagating comments, group assignments, or any field the conflict check does not compare.
- Changing how `state` is computed. A dual-stack hostname with the same IPv4 and IPv6 on
  every instance still shows **Conflict** today. That is a separate bug, so this plan does
  not touch `dns_records_list` or `app/routes/drift.py`.
- Adding entries to instances that lack them on Block Lists, Domains, and Groups. **Copy
  here** already covers presence. Those pages only change the enabled state.
- Drift page actions. Drift stays read-only and keeps its **Fix in** links.
- A new CNAME backend endpoint. CNAME propagation reuses `POST` and `PATCH /api/dns/cnames`.
- A version bump or release.
- Fresh-state reconcile for `dns_record_update`, `_delete_dns_host_record`, and the CNAME
  routes. They share the lost-response weakness, and a separate plan fixes them. That plan
  makes the other `dns.hosts` writers take the same `_dns_hosts_lock`.

## Approach

**One primitive covers both DNS requests.** "Use this instance's value" and "Edit everywhere"
both mean "set hostname H on instance X to value V". Use on other instances opens the Edit
everywhere dialog prefilled from the chosen cell. The two actions share one dialog, one
planner, and one runner.

**Writes stay one instance per request.** The frontend loops over target instances and
awaits each call before starting the next, as `runBulkSequentially` does. Each backend call
touches exactly one instance. No backend route fans out writes.

**DNS hosts get a new set endpoint. CNAMEs and enabled flags reuse existing routes.**

- A DNS hostname can hold several records on one instance. Dual-stack IPv4 plus IPv6 is the
  common case, and one `dns.hosts` line can carry sibling hostnames. Driving that from the
  frontend with the existing single-record `POST`/`PATCH`/`DELETE` would mean several
  requests per instance, with no rollback across them. `PUT /api/dns/records/hostname` does
  the whole set in one client session. It rewrites shared lines with `_rewrite_without` so
  sibling hostnames survive. On failure it re-reads `dns.hosts` and restores the original
  lines from that fresh state, so a write that landed but lost its response is still undone.
- `POST /api/dns/cnames` rejects a second CNAME for an alias. So an instance holds zero or
  one CNAME per alias, and the existing add and update routes cover propagation. An instance
  that somehow holds more than one is reported as blocked and not sent.
- Block Lists, Domains, and Groups already have per-instance `PATCH` routes that set
  `enabled`. Today they write unconditionally, and `adlist_update` always marks gravity
  pending. This plan adds a no-op check to all three, so they skip the write when the
  requested state equals fresh state.

**Diff before write happens twice.** The frontend planner sends only instances whose
current value differs. The backend re-reads the instance and diffs again. The set endpoint
takes `expected`, the addresses the UI showed, and returns 409 when the instance no longer
matches. The CNAME update route already 409s on a stale original, and add already 409s on an
existing alias. The enabled-state routes get a no-op check and no `expected`. They set an
absolute state, so an instance that changed to the requested state since page load is simply
skipped, and an instance that changed elsewhere still ends at the state the user chose.

**Targets are explicit and default conservatively.** The dialog lists every reachable
instance as a checkbox. Unreachable instances (present in `errors`) are not listed. The
default selection is the instances that currently hold the hostname or entry. An instance
missing the hostname is listed but unchecked, because a host may live on some Pi-holes on
purpose. The user ticks it to add the record there.

Alternatives rejected:
- A backend route that takes a list of instances and writes them in a loop. That puts two
  instances' writes in one operation, which invariant 1 forbids.
- Frontend-only DNS orchestration with existing routes. It cannot handle multi-record
  hostnames atomically per instance.
- A read-only "Use this value" confirmation, separate from Edit everywhere. It doubles the
  UI for no gain, because the prefilled editable dialog does both jobs.

## Files

- `app/routes/api.py` — add `DNSHostnameSet` and `DNSHostnameSetResult` models and the
  `dns_hostname_set` route.
- `app/routes/api.py` — no-op check in `adlist_update`, and the `_dns_hosts_lines` and
  `_dns_hosts_lock` helpers.
- `app/pihole_client.py` — `add_dns_host` and `delete_dns_host` pass `status_code` to
  `PiholeAPIError`.
- `app/routes/domains.py` — no-op check in `domain_update`.
- `app/routes/groups.py` — no-op check in `group_update`.
- `tests/test_api.py` — tests for `dns_hostname_set` and the `adlist_update` no-op check.
- `tests/test_domains.py` — `domain_update` no-op test; adjust existing update tests.
- `tests/test_groups.py` — `group_update` no-op test.
- `frontend/src/api.ts` — add the `DNSHostnameSet` and `DNSHostnameSetResult` types and the
  `setDNSHostname` client. Add `changed: boolean` to the `updateAdlist`, `updateDomain`, and
  `updateGroup` response types.
- `frontend/src/propagate.ts` — new. Planners, the sequential runner, and the summary text.
- `frontend/src/propagate.test.ts` — new. Vitest coverage for `propagate.ts`.
- `frontend/src/pages/DNSHostsTab.tsx` — Use on other instances, Edit everywhere, and the
  shared dialog.
- `frontend/src/pages/DNSCnamesTab.tsx` — the same for CNAMEs.
- `frontend/src/pages/AdlistsPage.tsx` — Use on other instances for enabled state.
- `frontend/src/pages/DomainsPage.tsx` — the same.
- `frontend/src/pages/GroupsPage.tsx` — the same.
- `app/static/ui/` — rebuilt frontend output.
- `docs/design.md` — §5.2 product rules, plus one line each in §5.3 Block lists, §5.5 Domain
  allow/deny overrides, and §5.6 Groups.
- `site/src/content/docs/reference/pages.mdx` — one sentence in the Local DNS section.

## Steps

1. **Backend models** in `app/routes/api.py`, next to `DNSRecordUpdate`. Use the exact shapes
   in Contracts. Add `Annotated` to the existing `from typing import ...` line.

2. **Backend route** `@router.put("/dns/records/hostname", response_model=DNSHostnameSetResult)`
   `def dns_hostname_set(payload: DNSHostnameSet) -> dict[str, Any]`:
   1. `instance = _instance(payload.instance)`. Normalize the hostname as the other DNS
      routes do (`strip().lower().rstrip(".")`).
   2. Validate every desired address with `_dns_record(hostname, address)`. It raises 422 on a
      bad address or hostname before any client call. Dedupe the desired list by
      `_canonical_addr`, keeping first-seen order.
   3. Hold `with _dns_hosts_lock(payload.instance):` from here through step 9, so the read,
      the `expected` check, the writes, and any reconcile are one critical section.
      `_dns_hosts_lock(name)` returns a module-level `threading.Lock` per instance name,
      created on first use under a guard lock, following the `threading.Lock` pattern in
      `app/config.py`. FilterHelm runs as one uvicorn process with no `--workers`, so an
      in-process lock serializes every FilterHelm call to this route. Only
      `dns_hostname_set` takes the lock in this plan.
      Open one `with _client(instance) as client:` session. Read
      `rows = _parse_dns_hosts(client.get_config())`.
      Select owners with `row["hostname"] == hostname`, then dedupe by `row["raw"]`, keeping
      first-seen order. `_parse_dns_hosts` emits one row per hostname on a line, so matching on
      `entry_hosts` would return a shared line once per sibling. A line that repeats the
      hostname would also appear twice, and `_rewrite_without` already drops every copy.
      `current = {row["entry_ip"] for row in owners}`.
   4. If `{_canonical_addr(a) for a in payload.expected} != current`, raise 409 with
      `"Records for this hostname changed; refresh and try again"`. Make no writes.
   5. `to_add` holds the desired canonical addresses not in `current`, as record lines
      `_dns_record(hostname, address)` using the submitted address text. `to_remove` holds
      the owners whose `entry_ip` is not in the desired set.
   6. If both are empty, return `changed: False` with empty lists. Make no writes and record
      no audit entry.
   7. Keep the config tree from step 3 (`tree = client.get_config()`) and take the snapshot
      `original = set(_dns_hosts_lines(tree))` before parsing rows. `_dns_hosts_lines(tree)`
      returns `get_setting(tree, "dns.hosts")` only when it is a list of strings, and raises
      `PiholeAPIError("Pi-hole returned no dns.hosts list")` otherwise. On the initial read
      that error surfaces as 502 through `_api_error` before any write. `_parse_dns_hosts`
      keeps its lenient `or []` for the read-only list page. Add first, then remove, so the hostname never resolves to nothing mid-change.
      Record each write before sending it. After it returns, mark it confirmed. Classify the
      write that raised:
      - Rejected: a `PiholeAPIError` whose `status_code` is 400–499 and that is not a
        `PiholeActionUnconfirmedError`. Pi-hole answered, so the write did not land and is
        not ours to undo.
      - Not sent: `httpx.ConnectError` or `httpx.ConnectTimeout`. The connection never
        opened, so the write did not land. Treat it like a rejected write.
      - Ambiguous: anything else (read timeout, other transport error, 5xx, missing
        `status_code`). It may have landed, now or later.
      Only confirmed writes plus an ambiguous failed write are "ours". A rejected write is
      dropped from the reconcile sets, so another writer's line is never touched.
      - Call `client.add_dns_host(line)` for each `to_add`.
      - For each `to_remove` owner, call `client.delete_dns_host(owner["raw"])`. Then, if
        `_rewrite_without(owner["raw"], hostname)` returns a replacement, call
        `client.add_dns_host(replacement)`. Do not call `_delete_dns_host_record`, because its
        nested rollback would compete with step 8.
   8. On any exception from step 7, reconcile against fresh state.
      - Re-read `fresh = set(_dns_hosts_lines(client.get_config()))`.
      - Pending check. If the failed write was ambiguous and its effect is not visible in
        `fresh` (an add whose line is absent, or a delete whose line is still present), its
        outcome is still unknown and it may land later. Make no further writes: no restore
        and no delete. Call `_partial_dns_failure(payload.instance,
        "dns_hostname_set_unverified", removed=<our owner raws>, added=<our added lines>)`.
        An extra record is visible and fixable. A deleted record cannot be seen coming.
      - Otherwise continue. An ambiguous write whose effect is visible is treated as landed.
      - Restore first. For each of our owner `raw` removals that is in `original` and absent
        from `fresh`, call `client.add_dns_host(raw)`.
      - Then remove. For each of our added lines (new addresses and replacements) that is in
        `fresh` and not in `original`, call `client.delete_dns_host(line)`. Never delete a
        line that was in `original`.
      - If any original owner `raw` could not be restored, keep every new address line for
        this hostname (the `to_add` lines) and report them as still present. The hostname
        then resolves to the requested value instead of to nothing.
      - A failed restore leaves its replacement in place, so sibling hostnames keep
        resolving. Do not retry.
      - A line counts as still missing or still present when its restore or delete call
        raised. Do not re-read a second time.
      - After the restore and remove passes, if any owner `raw` is still missing or any added
        line is still present, call `_partial_dns_failure(payload.instance,
        "dns_hostname_set_orphaned", removed=<owner raws still missing>, added=<added lines
        still present>)`.
      - If the fresh re-read raises, including `_dns_hosts_lines` rejecting a missing or
        malformed list, call `_partial_dns_failure(payload.instance,
        "dns_hostname_set_unverified", removed=<our owner raws>, added=<our added lines>)`.
        The state cannot be verified, so report every write that may have landed.
      - Otherwise re-raise the original exception, so the outer handler maps it through
        `_api_error`. Wrap the whole body in the same `except HTTPException: raise` /
        `except Exception: raise _api_error(exc)` shape as the other DNS routes.
   8a. In `app/pihole_client.py`, pass `status_code=resp.status_code` to the
       `PiholeAPIError` that `add_dns_host` and `delete_dns_host` raise for a non-2xx
       response. Change nothing else in the client.
   9. On success, call `_audit_landed_write(payload.instance, "dns_hostname_set",
      {"dns.hosts": [owner raws removed]}, {"dns.hosts": [added lines + replacement lines]})`.
      Return `changed: True`, plus `added` (the added record lines) and `removed` (the
      removed owners' raws).

3. **No-op checks on the enabled-state routes.** In each route, after `before` is read and
   the targets are resolved, compare them with `before` inside the same client session.
   - `adlist_update` and `domain_update`: unchanged when
     `target_enabled == before.enabled` and `set(target_groups) == set(before.groups)`.
   - `group_update`: unchanged when `payload.enabled == before.enabled`.
   - Unchanged: make no client write, record no audit entry, and (adlists) do not call
     `mark_gravity_pending`. Return the usual body with `changed: False`. For adlists,
     `gravity_pending` is `False`.
   - Changed: behave exactly as today, and add `changed: True` to the body. Adlists keep
     `gravity_pending: True`.
   - Existing tests whose parametrized cases request the current state (for example
     `before_enabled=True` with `{"enabled": True}` in `test_adlist_update_group_targeting`
     and `test_domain_update_group_targeting`) now hit the no-op path. Split those cases out
     or branch the assertions on whether the request changes anything. Do not weaken the
     assertions for the changing cases. Add `changed` to exact-dict result assertions.

4. **`frontend/src/api.ts`** — add the types and `setDNSHostname` client from Contracts. Add
   `changed: boolean` to the `updateAdlist`, `updateDomain`, and `updateGroup` response types.

5. **`frontend/src/propagate.ts`** — pure functions with no React imports.
   - `planDNSHostname(row: DNSRow, addresses: string[], targets: string[]): DNSHostnameStep[]`.
     One step per target: `{ instance, expected, addresses, changed }`. `expected` is the
     instance's current addresses from `row.instances[instance] ?? []`. `changed` is false
     only when the trimmed, lowercased address sets are equal.
   - `planCname(row: CNAMERow, value: { target: string; ttl: number | null }, targets: string[]): CnameStep[]`.
     `kind` is set per target as follows:
     - `'add'` when the instance holds no CNAME for the alias.
     - `'skip'` when it holds one whose normalized target (lowercase, trailing dot
       stripped) and ttl both match.
     - `'update'` when it holds one that differs. The step carries `old: CNAMERecord`.
     - `'blocked'` when it holds more than one.
   - `planEnabled(instances: Record<string, { enabled: boolean }>, enabled: boolean, source: string): string[]`.
     Returns the instances other than `source` that hold the entry and whose `enabled`
     differs, in `instances` key order.
   - `runPerInstance<S extends { instance: string }>(steps: S[], send: (step: S) => Promise<boolean>): Promise<PropagationOutcome>`.
     Awaits one step at a time, never in parallel. Add the same invariant #1 comment as
     `bulk.ts`. `send` resolves to the server's `changed` flag. A thrown error is recorded as
     `{ instance, error: message }`, and the run continues with the next instance.
   - `summarizePropagation(outcome: PropagationOutcome): { text: string; failed: boolean }`.
     The text reads like `"Updated 2 instances; 1 already matched; failed on pihole3: <error>"`.
     Omit zero-count clauses.
   - `defaultTargets(instances: Record<string, unknown>, reachable: string[], exclude?: string): string[]`.
     Returns the reachable instances that hold the entry, minus `exclude`.

6. **`DNSHostsTab.tsx`**.
   - State: `everywhere?: { row: DNSRow; source?: string }`, plus a second
     `Form.useForm<{ addresses: string[]; targets: string[] }>()`.
   - Reachable instances are `instanceNames.filter((name) => !errors[name])`.
   - In each populated instance cell, when `row.state !== 'consistent'`, add a small text
     button.
     - Icon: `<CopyOutlined />`.
     - Tooltip: "Use on other instances".
     - `aria-label`: `` `Use ${instance}'s ${row.hostname} records on other instances` ``.
     - Action: opens the dialog with `addresses` set to that cell's addresses and `targets`
       set to `defaultTargets(row.instances, reachable, instance)`.
   - In the Hostname cell, add a small text button.
     - Icon: `<EditOutlined />`.
     - Tooltip: "Edit everywhere".
     - `aria-label`: `` `Edit ${row.hostname} on every instance` ``.
     - Action: opens the dialog with `addresses` set to the first populated instance's
       addresses and `targets` set to `defaultTargets(row.instances, reachable)`.
   - Dialog:
     - Title: `` `Edit ${hostname} everywhere` ``, or
       `` `Use ${source}'s ${hostname} everywhere` `` when opened from a cell.
     - `addresses`: AntD `Select mode="tags"` with `tokenSeparators={[',', ' ']}`. Required,
       with at least one entry.
     - `targets`: `Checkbox.Group` over the reachable instances. Required, with at least one.
     - Hostname: read-only text.
     - `okText`: "Review change".
   - Review: build `planDNSHostname`. If no step is `changed`, show
     `message.info('Every selected instance already matches')` and stop. Otherwise call
     `modal.confirm`, listing each changed instance as `before → after`, and listing
     unchanged ones as "already matches". The confirm also states "Changes apply one
     instance at a time." `okText` is "Apply changes".
   - Apply: call `runPerInstance` over the changed steps, with
     `send = (step) => api.setDNSHostname({ instance, hostname, addresses, expected }).then((r) => r.changed)`.
     Show `summarizePropagation` with `message.warning(text, 10)` on failure and
     `message.success` otherwise. Close the dialog and call `load()`.

7. **`DNSCnamesTab.tsx`** — the same structure as step 6.
   - Dialog fields: `target` (Input, required) and `ttl` (InputNumber, the same bounds as the
     existing form), plus `targets`.
   - The planner is `planCname`. The confirm lists `add` / `update` steps with before → after.
     `skip` steps show as "already matches". `blocked` steps show as "has more than one
     CNAME for this alias; resolve it manually" and are not sent.
   - `send`:
     - `add` → `api.addDNSCname({ instance, hostname, target, ttl })`, resolving `true`.
     - `update` → `api.updateDNSCname({ instance, hostname, target, ttl, old_hostname: old.hostname, old_target: old.target, old_ttl: old.ttl })`,
       resolving `r.changed`.

8. **`AdlistsPage.tsx`, `DomainsPage.tsx`, `GroupsPage.tsx`**. When `row.state === 'conflict'`,
   add the same `<CopyOutlined />` button beside each instance's Switch.
   - Tooltip: `` `Set ${item.enabled ? 'enabled' : 'disabled'} on other instances` ``.
   - `aria-label`: `` `Use ${instance}'s enabled state on other instances` ``.
   - Click: compute `planEnabled(row.instances, item.enabled, instance)` and show a
     `modal.confirm` listing those instances with
     `Enabled → Disabled` / `Disabled → Enabled`, plus "Changes apply one instance at a
     time."
   - Block Lists add one line: "Each changed instance will need a gravity update."
   - Groups add one line when `row.name === 'Default'` and the chosen state is disabled. It
     reuses the existing Default-group warning text.
   - Apply with `runPerInstance`, using the page's existing update client:
     - `api.updateAdlist(instance, row.address, enabled)`
     - `api.updateDomain(instance, row.domain, row.type, row.kind, enabled)`
     - `api.updateGroup(instance, row.name, enabled)`
   - Each resolves `r.changed`. Respect the page's existing `working` flag while running.
     Then call `load()`. Single-row toggles ignore the new field.

9. **Build**. Run `cd frontend && npm run build && npm run lint && npm test`. Commit
   `app/static/ui/`.

10. **Docs**.
   - `docs/design.md` §5.2: replace "Add, edit, and delete records on one selected instance."
     with three bullets:
     - Add, edit, and delete records on one selected instance.
     - Edit a hostname everywhere: one dialog sets the value, and each selected instance is
       updated in turn after a reviewed diff.
     - Use one instance's value on other instances. This is the same dialog, prefilled from
       the chosen cell.
   - In the Block Lists, Domains, and Groups sections, add one bullet: "Use one instance's
     enabled state on the other instances that hold the entry, one instance at a time."
   - `site/src/content/docs/reference/pages.mdx`: add one sentence to the Local DNS paragraph
     saying a conflict can be resolved by choosing one instance's value, and that
     **Edit everywhere** changes a hostname on several instances in turn. The file has no
     Block Lists, Domains, or Groups sections, so add none.
   - Run `cd site && npm ci && npm run build && npm audit`.

## Contracts

**New route** `PUT /api/dns/records/hostname`. It is under `/api`, so it sits behind the
auth middleware and the same-origin/body-limit hardening.

Backend (`app/routes/api.py`):

```python
DNSAddress = Annotated[str, Field(min_length=1, max_length=45)]


class DNSHostnameSet(BaseModel):
    instance: str = Field(min_length=1, max_length=100)
    hostname: str = Field(min_length=1, max_length=253)
    addresses: list[DNSAddress] = Field(min_length=1, max_length=16)
    expected: list[DNSAddress] = Field(default_factory=list, max_length=64)


class DNSHostnameSetResult(BaseModel):
    instance: str
    hostname: str
    changed: bool
    added: list[str]     # record lines added, e.g. "10.0.0.5 nas.lan"
    removed: list[str]   # raw dns.hosts lines removed or rewritten
```

Errors:

| Status | Detail | When |
| --- | --- | --- |
| 404 | (existing `_instance` message) | unknown instance |
| 422 | `Enter a valid IPv4 or IPv6 address` / `Enter a valid DNS hostname` | bad input, before any client call |
| 409 | `Records for this hostname changed; refresh and try again` | `expected` ≠ current address set |
| 502 | `Partially applied — …` | reconcile left lines missing or extra, or the re-read failed (`_partial_dns_failure`) |
| 502/503 | via `_api_error` | Pi-hole or transport error, reconciled back to the original lines |

Frontend (`frontend/src/api.ts`):

```ts
export interface DNSHostnameSet {
  instance: string
  hostname: string
  addresses: string[]
  expected: string[]
}

export interface DNSHostnameSetResult {
  instance: string
  hostname: string
  changed: boolean
  added: string[]
  removed: string[]
}

// in api:
setDNSHostname: (input: DNSHostnameSet) =>
  request<DNSHostnameSetResult>('/api/dns/records/hostname', { method: 'PUT', body: JSON.stringify(input) }),
```

**Audit events**: `dns_hostname_set` on success. `dns_hostname_set_orphaned` when the
reconcile leaves lines missing or extra. `dns_hostname_set_unverified` when the re-read after a
failure itself fails. Both carry the `dns.hosts` key, as the existing DNS events do.

**Unchanged routes reused by the frontend**: `POST`/`PATCH /api/dns/cnames`.

**Changed routes**: `PATCH /api/adlists/{instance}`, `PATCH /api/domains/{instance}`, and
`PATCH /api/groups/{instance}` add `changed: bool` to their response. The field is additive.
Requests and error responses do not change. A request equal to current state now returns
`changed: false`, makes no write and no audit entry, and for adlists returns
`gravity_pending: false` without marking gravity pending.

No config keys and no DB changes.

## Tests

Backend, `tests/test_api.py`. Use `FakePiholeClient` and its `dns.hosts` list.

- `test_dns_hostname_set_replaces_single_address` — stored `10.0.0.4 nas.lan`, set
  `["10.0.0.5"]` with expected `["10.0.0.4"]`. Asserts that hosts end as `["10.0.0.5 nas.lan"]`,
  that the add happens before the delete, that `changed` is true, and that
  `added`/`removed` are correct.
- `test_dns_hostname_set_noop_makes_no_writes` — desired equals current. Asserts that
  `changed` is false, that no add or delete is called (a fake that fails on write), and that
  no audit entry is recorded.
- `test_dns_hostname_set_rejects_stale_expected` — expected `["10.0.0.9"]` against stored
  `10.0.0.4`. Asserts 409 and no writes.
- `test_dns_hostname_set_adds_to_instance_without_hostname` — expected `[]` with no stored
  record. Asserts one add and no delete.
- `test_dns_hostname_set_preserves_sibling_hostnames` — stored `10.0.0.4 nas.lan files.lan`,
  set nas to `10.0.0.5`. Asserts hosts contain `10.0.0.4 files.lan` and `10.0.0.5 nas.lan`,
  and that the shared line is deleted exactly once.
- `test_dns_hostname_set_dedupes_repeated_hostname_line` — stored `10.0.0.4 nas.lan NAS.lan`,
  set `["10.0.0.5"]`. Asserts one delete, no replacement line, and hosts end as
  `["10.0.0.5 nas.lan"]`.
- `test_dns_hostname_set_keeps_matching_dual_stack_record` — stored `10.0.0.4 nas.lan` and
  `fd00::10 nas.lan`, set `["10.0.0.5", "fd00::10"]`. Asserts the IPv6 line is untouched and
  only the IPv4 line is swapped.
- `test_dns_hostname_set_compares_canonical_ipv6` — expected `["fd00:0:0::10"]` matches
  stored `fd00::10`. Asserts no 409.
- `test_dns_hostname_set_dedupes_desired_addresses` — desired `["10.0.0.5", "10.0.0.5"]`.
  Asserts exactly one add.
- `test_dns_hostname_set_rejects_invalid_address` — desired `["not-an-ip"]`. Asserts 422 and
  no client calls.
Failure tests use a stateful fake whose writes can fail before or after changing state.
Assert final `dns.hosts` contents and audit events in each.

- `test_dns_hostname_set_rolls_back_adds_when_add_fails` — the second add raises before
  landing. Asserts the first add is deleted, no owner is removed, and the error surfaces as
  502/503 with no audit.
- `test_dns_hostname_set_restores_removed_line_when_remove_fails` — the delete raises before
  landing. Asserts the landed add is deleted and the original line is present.
- `test_dns_hostname_set_restores_before_deleting_replacement` — stored
  `10.0.0.4 nas.lan files.lan` and `fd00::10 nas.lan`. The sibling rewrite lands, the
  `fd00::10` delete fails, and the re-add of the shared line fails. Asserts
  `10.0.0.4 files.lan` is still present, the restore was attempted before any replacement
  delete, and `dns_hostname_set_orphaned` lists the shared line as removed.
- `test_dns_hostname_set_reconciles_delete_that_landed_then_timed_out` — the delete removes
  the line and then raises `httpx.ReadTimeout`. Asserts the original line is restored, the
  added line is removed, and no audit is recorded.
- `test_dns_hostname_set_reconciles_add_that_landed_then_timed_out` — an add stores the line
  and then raises. Asserts the line is removed and no owner is touched.
- `test_dns_hostname_set_keeps_preexisting_replacement_line` — stored `10.0.0.4 files.lan` and
  `10.0.0.4 nas.lan files.lan`. A later write fails. Asserts rollback does not delete
  `10.0.0.4 files.lan`.
- `test_dns_hostname_set_reports_partial_failure_when_rollback_fails` — the delete raises and
  the rollback delete also raises. Asserts 502 `Partially applied` and the
  `dns_hostname_set_orphaned` audit with the exact leftover lines.
- `test_dns_hostname_set_does_not_undo_concurrent_success` — stored `10.0.0.4 nas.lan`. Before
  this request's delete, the fake simulates another request: it removes `10.0.0.4 nas.lan`
  and adds `10.0.0.5 nas.lan`. This request sets `10.0.0.6`, and its delete raises
  `PiholeAPIError(status_code=404)`. Asserts `10.0.0.6 nas.lan` is removed,
  `10.0.0.4 nas.lan` is not restored, and `10.0.0.5 nas.lan` remains.
- `test_dns_hostname_set_ignores_rejected_add` — the add raises
  `PiholeAPIError(status_code=400)` while another writer's identical line is present.
  Asserts the reconcile does not delete that line.
- `test_dns_hostname_set_compensates_5xx_that_landed` — an add stores the line and raises
  `PiholeAPIError(status_code=500)`. Asserts the line is removed.
- `test_dns_hostname_set_reports_unverified_when_reread_lacks_hosts` — a write raises and the
  re-read returns a config without `dns.hosts`. Asserts 502 and the
  `dns_hostname_set_unverified` audit.
- `test_dns_hostname_set_rejects_config_without_hosts` — the initial read has no
  `dns.hosts`. Asserts 502 and no writes.
- Existing failure tests that inject a "before landing" failure must raise
  `PiholeAPIError` with a 4xx `status_code`. Timeout tests stay as they are.
- `test_dns_hostname_set_reports_unverified_when_reread_fails` — a write raises and the
  re-read raises. Asserts 502 and the `dns_hostname_set_unverified` audit listing every
  attempted line.
- Remove `test_dns_hostname_set_partial_sibling_failure`. The route no longer calls
  `_delete_dns_host_record`, so the helper's nested 502 cannot occur.
- Update `test_dns_hostname_set_restores_before_deleting_replacement` to the restore-failure
  rule. It covers the same failed-restore case, so it now asserts `10.0.0.5 nas.lan` is kept
  (no delete of it after the failed restore) and that the orphaned audit lists both the
  replacement and `10.0.0.5 nas.lan` as still present. Keep its restore-before-delete
  ordering assertion.
- `test_dns_hostname_set_keeps_new_address_when_restore_fails` — stored
  `10.0.0.4 nas.lan files.lan`. The new add lands, the shared-line delete lands, the
  replacement add fails, and the restore of the shared line fails. Asserts
  `10.0.0.5 nas.lan` is still present and `dns_hostname_set_orphaned` lists the shared line
  as removed and `10.0.0.5 nas.lan` among the lines still present.
- `test_dns_hostname_set_leaves_state_when_timed_out_delete_is_pending` — the shared-line
  delete raises `httpx.ReadTimeout` without landing. The fake applies that delete only after
  the reconcile read. Asserts no write happens during the reconcile, the
  `dns_hostname_set_unverified` audit lists every attempted line, and after the late delete
  `10.0.0.5 nas.lan` is still present.
- `test_dns_hostname_set_treats_connect_error_as_not_sent` — a delete raises
  `httpx.ConnectError` without landing. Asserts the normal clean rollback: the landed add is
  deleted, the original line is untouched, and no audit is recorded.
- `test_dns_hostname_set_serializes_concurrent_calls` — request A blocks inside its first
  write on a `threading.Event`. Request B starts in a second thread for the same instance and
  hostname, with the same `expected`. Asserts B makes no config read while A holds the lock,
  that A succeeds once released, and that B then fails with 409. Every wait uses a timeout so
  the test cannot hang.
- `test_dns_hostname_set_route_is_put` — the route is registered at
  `/api/dns/records/hostname` with method `PUT`.
- `test_adlist_update_noop_makes_no_write` — request equals stored enabled and groups
  (groups in a different order). Asserts no `update_adlist` call, no audit entry,
  `changed` false, `gravity_pending` false, and no instance added to pending gravity.
- `test_adlist_update_reports_changed` — a real change returns `changed` true and marks
  gravity pending.

Backend, `tests/test_domains.py` and `tests/test_groups.py`:

- `test_domain_update_noop_makes_no_write` — request equals stored state. Asserts no
  `update_domain` call, no audit entry, and `changed` false.
- `test_group_update_noop_makes_no_write` — request equals stored enabled. Asserts no
  `update_group` call, no audit entry, and `changed` false.
- `test_group_update_reports_changed` — a real toggle returns `changed` true.

Frontend, `frontend/src/propagate.test.ts`:

- `planDNSHostname` — marks unchanged when the sets match regardless of order or case. Marks
  changed for a missing instance (`expected: []`). Carries `expected` from the row.
- `planCname` — covers each `add` / `skip` / `update` / `blocked` case. Trailing-dot and case
  normalization yields `skip`. A TTL difference alone yields `update`.
- `planEnabled` — excludes the source, instances lacking the entry, and instances that
  already match.
- `defaultTargets` — excludes unreachable instances, instances without the entry, and
  `exclude`.
- `runPerInstance` — calls `send` strictly sequentially. A deferred-promise test asserts the
  second call does not start before the first resolves. It continues after a throw, and it
  sorts results into changed, unchanged, and failed.
- `summarizePropagation` — checks the text for all-success, mixed, and all-failed cases, and
  omits zero-count clauses.

## Invariants at risk

1. **One instance mutated at a time** — directly in play. Every new action loops in the
   frontend and awaits each instance's request before sending the next (`runPerInstance`). A
   test asserts this. The new backend route accepts one `instance` and writes only to it.
   There is no multi-instance write route.
2. **Diff before write** — the planners send only instances that differ. `dns_hostname_set`
   re-reads fresh state, diffs it, returns `changed: False` without writing when nothing
   differs, and 409s on a stale `expected`. On failure it reconciles against a fresh read and
   restores original lines before deleting anything, so sibling hostnames survive a failed
   rollback. It undoes only writes that returned success or failed ambiguously, so a write
   Pi-hole rejected never causes it to touch another writer's line. The reconcile never
   deletes while an ambiguous write's outcome is unknown, and it keeps the hostname's new
   address when an original line cannot be restored. A per-instance lock
   serializes concurrent `dns_hostname_set` calls, so a second call sees the first call's
   result and 409s on its stale `expected`.
   Known limitation, accepted: writers outside FilterHelm (Pi-hole's own web UI) are not
   serialized, because Pi-hole's item-level writes take no precondition. If such a writer
   adds the identical line while this route's add times out without landing, the reconcile
   deletes that line. The window is one request timeout, and the deleted line is the record
   this request tried to create. The CNAME routes keep their existing stale-state
   checks. The adlist, domain, and group `PATCH` routes gain a no-op check against fresh
   state, so a request that matches the instance writes nothing even when the page was stale.
3. **Gravity gated behind real changes** — Block Lists propagation only calls
   `updateAdlist` for instances whose enabled state differs. `adlist_update` re-checks
   against fresh state and marks gravity pending only when it writes, so a stale page
   cannot mark gravity pending for a list that did not change. Nothing triggers a gravity update. The confirm tells the
   user a gravity update is needed.
4. **No background scheduler** — every write starts from a confirmed user click. Nothing
   runs on load or on a timer.
5. **Credentials stay in FastAPI** — the new route takes instance names only. No Pi-hole URL
   or password enters a request or response.
6. **Outbound URLs via `url_policy`** — no new outbound target. The route uses the existing
   `_client(instance)`.
7. **Auth middleware** — the route is under `/api` with no exemption.
8. **Compiled frontend committed** — step 9 rebuilds and commits `app/static/ui/`.
   `site/dist/` is not committed.
9. **`main` is production** — the work lands on `feature/0053-apply-value-everywhere`.

## Acceptance criteria

- [ ] Local DNS conflict row: clicking the copy icon on instance A opens the dialog prefilled
      with A's addresses, with the instances holding the hostname (minus A) checked. Apply
      leaves every checked instance with A's addresses. The row turns **Consistent** after
      reload when all instances were included.
- [ ] Local DNS **Edit everywhere**: changing `nas.lan` from `.4` to `.5` on two instances
      takes one dialog and one confirmation. The network log shows two sequential
      `PUT /api/dns/records/hostname` calls, the second starting after the first returned.
- [ ] An instance missing the hostname is listed unchecked. Ticking it adds the record there.
- [ ] An unreachable instance is not offered as a target.
- [ ] Re-applying the same value reports "already matches" and sends no request.
- [ ] Editing a record on the Pi-hole between load and apply yields a 409 for that instance,
      and the other instances still apply. The summary names the failed instance.
- [ ] A sibling hostname on a shared `dns.hosts` line survives a change.
- [ ] CNAME: the copy icon and **Edit everywhere** use `POST`/`PATCH /api/dns/cnames`, one
      instance at a time. A TTL-only difference is resolved.
- [ ] Block Lists / Domains / Groups conflict rows show the copy icon beside each Switch.
      Apply flips only the differing instances. Block Lists show gravity pending for those
      instances only.
- [ ] Toggling a Block List on the Pi-hole between load and apply, to the state the user is
      applying, leaves that instance unwritten, unaudited, and without gravity pending. The
      summary counts it as "already matched".
- [ ] Consistent rows show no copy icon. Missing-only rows on Local DNS and CNAME show it,
      because their state is not consistent.
- [ ] `docs/design.md` and `site/.../pages.mdx` describe the new actions.
- [ ] `./.venv/bin/pytest` green
- [ ] `npm run build` + `npm run lint` + `npm test` clean, `app/static/ui/` committed
- [ ] `cd site && npm ci && npm run build` clean, `npm audit` reviewed, `site/dist/` not
      committed
