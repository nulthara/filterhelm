import { expect, it } from 'vitest'
import { needsAppPassword } from './instancePassword'

const original = { base_url: 'https://pi.local', verify_ssl: true }

it.each([
  ['https://pi.local', false],
  ['https://pi.local/', false],
  ['https://other.local', true],
  ['http://pi.local', true],
  ['https://pi.local:8443', true],
  ['invalid', true],
] as const)('checks password re-entry for %s', (base_url, required) => {
  expect(needsAppPassword(original, { ...original, base_url })).toBe(required)
})

it('requires the password only when turning verification off', () => {
  const insecure = { ...original, verify_ssl: false }
  expect(needsAppPassword(original, insecure)).toBe(true)
  expect(needsAppPassword(insecure, original)).toBe(false)
})
