import { afterEach, expect, it, vi } from 'vitest'
import { api } from './api'

afterEach(() => {
  vi.unstubAllGlobals()
})

it('resolves API requests relative to root and custom UI mounts', async () => {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    expect(input).toBeTypeOf('string')
    return Promise.resolve({
      ok: true,
      status: 200,
      json: async () => ({ version: '1.0.9' }),
    })
  })
  vi.stubGlobal('fetch', fetchMock)

  await api.version()

  const input = String(fetchMock.mock.calls[0][0])
  expect(input).toBe('../api/version')
  expect(new URL(input, 'https://example.test/app/').pathname).toBe('/api/version')
  expect(new URL(input, 'https://example.test/dns/app/').pathname).toBe('/dns/api/version')
  expect(new URL(input, 'https://example.test/dns/filterhelm/app/').pathname).toBe('/dns/filterhelm/api/version')
})

it('uses the same relative paths for downloads', async () => {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    expect(input).toBeTypeOf('string')
    return Promise.resolve({
      ok: true,
      headers: { get: () => null },
      blob: async () => new Blob(['backup']),
    })
  })
  vi.stubGlobal('fetch', fetchMock)

  await api.downloadBackup('pihole one')

  expect(String(fetchMock.mock.calls[0][0])).toBe('../api/instances/pihole%20one/backup')
})
