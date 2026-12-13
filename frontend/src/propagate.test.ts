import { expect, it } from 'vitest'
import { defaultTargets, planCname, planDNSHostname, planEnabled, runPerInstance, summarizePropagation } from './propagate'

it('compares address sets and keeps the original addresses for stale checks', () => {
  const hostname = 'nas.lan'
  const expected = ['FD00::10', '10.0.0.4']
  const records = expected.map((address) => ({ hostname, address, raw: `${address} ${hostname}` }))
  const addresses = ['10.0.0.4', ' fd00::10 ', 'fd00::10']
  const instances = { a: records, b: records.slice(1) }
  expect(planDNSHostname({ hostname, instances, state: 'conflict' }, addresses, ['a', 'b', 'c'])).toEqual([
    { instance: 'a', expected, addresses, changed: false },
    { instance: 'b', expected: ['10.0.0.4'], addresses, changed: true },
    { instance: 'c', expected: [], addresses, changed: true },
  ])
})

it('plans CNAME adds, normalized matches, TTL-only and target changes, and ambiguous aliases', () => {
  const hostname = 'alias.lan'
  const old = { hostname, target: 'NAS.lan.', ttl: 60, raw: 'alias.lan,NAS.lan.,60' }
  const different = { ...old, target: 'other.lan' }
  const instances = { a: [old], b: [{ ...old, ttl: null }], c: [old, different], d: [different] }
  expect(planCname({ hostname, instances, state: 'conflict' }, { target: 'nas.lan', ttl: 60 }, ['a', 'b', 'c', 'd', 'e'])).toEqual([
    { instance: 'a', kind: 'skip' },
    { instance: 'b', kind: 'update', old: instances.b[0] },
    { instance: 'c', kind: 'blocked' },
    { instance: 'd', kind: 'update', old: different },
    { instance: 'e', kind: 'add' },
  ])
})

it('only toggles differing entries other than the source, in key order', () => {
  const instances = { a: { enabled: true }, c: { enabled: false }, b: { enabled: false } }
  expect(planEnabled(instances, true, 'a')).toEqual(['c', 'b'])
  expect(planEnabled(instances, true, 'c')).toEqual(['b'])
})

it('defaults to reachable holders other than the excluded instance', () => {
  expect(defaultTargets({ a: [1], b: [1], c: [1], d: [] }, ['a', 'b', 'd', 'e'], 'a')).toEqual(['b'])
})

it('waits for each send and continues after failures', async () => {
  let release!: (value: boolean) => void
  const first = new Promise<boolean>((resolve) => { release = resolve })
  const calls: string[] = []
  const run = runPerInstance(['a', 'b', 'c'].map((instance) => ({ instance })), async ({ instance }) => {
    calls.push(instance)
    if (instance === 'a') return first
    if (instance === 'b') throw new Error('stale')
    return false
  })
  await Promise.resolve()
  expect(calls).toEqual(['a'])
  release(true)
  expect(await run).toEqual({ changed: ['a'], unchanged: ['c'], failed: [{ instance: 'b', error: 'stale' }] })
  expect(calls).toEqual(['a', 'b', 'c'])
})

it('summarizes successful, mixed and failed runs without zero clauses', () => {
  const failed = [{ instance: 'c', error: 'stale' }]
  expect(summarizePropagation({ changed: ['a'], unchanged: [], failed: [] }))
    .toEqual({ text: 'Updated 1 instance', failed: false })
  expect(summarizePropagation({ changed: ['a', 'b'], unchanged: ['d'], failed }))
    .toEqual({ text: 'Updated 2 instances; 1 already matched; failed on c: stale', failed: true })
  expect(summarizePropagation({ changed: [], unchanged: [], failed }))
    .toEqual({ text: 'failed on c: stale', failed: true })
})
