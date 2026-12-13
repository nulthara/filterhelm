import type { CNAMERecord, CNAMERow, DNSRow } from './api'

export interface DNSHostnameStep {
  instance: string
  expected: string[]
  addresses: string[]
  changed: boolean
}

function addressSet(addresses: string[]) {
  return new Set(addresses.map((address) => address.trim().toLowerCase()))
}

export function planDNSHostname(row: DNSRow, addresses: string[], targets: string[]): DNSHostnameStep[] {
  const desired = addressSet(addresses)
  return targets.map((instance) => {
    const expected = (row.instances[instance] ?? []).map((record) => record.address)
    const current = addressSet(expected)
    const changed = current.size !== desired.size || [...current].some((address) => !desired.has(address))
    return { instance, expected, addresses, changed }
  })
}

export type CnameStep =
  | { instance: string; kind: 'add' }
  | { instance: string; kind: 'update'; old: CNAMERecord }
  | { instance: string; kind: 'skip' | 'blocked' }

function normalizeTarget(target: string) {
  return target.trim().toLowerCase().replace(/\.+$/, '')
}

export function planCname(row: CNAMERow, value: { target: string; ttl: number | null }, targets: string[]): CnameStep[] {
  return targets.map((instance) => {
    const records = row.instances[instance] ?? []
    if (!records.length) return { instance, kind: 'add' }
    if (records.length > 1) return { instance, kind: 'blocked' }
    const old = records[0]
    if (normalizeTarget(old.target) === normalizeTarget(value.target) && old.ttl === value.ttl) {
      return { instance, kind: 'skip' }
    }
    return { instance, kind: 'update', old }
  })
}

export function planEnabled(instances: Record<string, { enabled: boolean }>, enabled: boolean, source: string): string[] {
  return Object.keys(instances).filter((name) => name !== source && instances[name].enabled !== enabled)
}

export function defaultTargets(instances: Record<string, unknown>, reachable: string[], exclude?: string): string[] {
  return reachable.filter((name) => {
    const entry = instances[name]
    return name !== exclude && Object.hasOwn(instances, name) && (Array.isArray(entry) ? entry.length > 0 : entry != null)
  })
}

export interface PropagationOutcome {
  changed: string[]
  unchanged: string[]
  failed: { instance: string; error: string }[]
}

export async function runPerInstance<S extends { instance: string }>(
  steps: S[], send: (step: S) => Promise<boolean>,
): Promise<PropagationOutcome> {
  const outcome: PropagationOutcome = { changed: [], unchanged: [], failed: [] }
  // Invariant #1: await one instance at a time; concurrent logins can race into a 401.
  for (const step of steps) {
    try {
      const changed = await send(step)
      if (changed) outcome.changed.push(step.instance)
      else outcome.unchanged.push(step.instance)
    } catch (error) {
      outcome.failed.push({ instance: step.instance, error: error instanceof Error ? error.message : String(error) })
    }
  }
  return outcome
}

export function summarizePropagation(outcome: PropagationOutcome): { text: string; failed: boolean } {
  const { changed, unchanged, failed } = outcome
  const parts = []
  if (changed.length) parts.push(`Updated ${changed.length} instance${changed.length === 1 ? '' : 's'}`)
  if (unchanged.length) parts.push(`${unchanged.length} already matched`)
  for (const { instance, error } of failed) parts.push(`failed on ${instance}: ${error}`)
  return { text: parts.join('; '), failed: failed.length > 0 }
}
