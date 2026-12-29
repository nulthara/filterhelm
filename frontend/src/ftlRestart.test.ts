import { describe, expect, it } from 'vitest'
import type { Change, SettingValue } from './api'
import { restartWarning, settingsRestartDNS } from './ftlRestart'

function change(key: string, before: SettingValue, after: SettingValue): Change {
  return { key, label: key, before, after, before_display: String(before), after_display: String(after) }
}

const upstream = change('dns.upstreams', ['1.1.1.1'], ['9.9.9.9'])
const raised = change('misc.privacylevel', 1, 2)

describe('settingsRestartDNS', () => {
  it.each([
    upstream,
    change('dns.queryLogging', true, false),
    change('dns.revServers', [], ['true,192.0.2.0/24,192.0.2.1']),
  ])('warns for $key', (entry) => {
    expect(settingsRestartDNS([entry])).toBe(true)
  })

  it('warns only for a known decrease in privacy level', () => {
    expect(settingsRestartDNS([change('misc.privacylevel', 2, 1)])).toBe(true)
    expect(settingsRestartDNS([raised])).toBe(false)
    expect(settingsRestartDNS([change('misc.privacylevel', null, 1)])).toBe(false)
  })

  it('ignores an empty diff', () => {
    expect(settingsRestartDNS([])).toBe(false)
  })

  it('warns for an upstream change even when privacy increases', () => {
    expect(settingsRestartDNS([raised, upstream])).toBe(true)
  })
})

describe('restartWarning', () => {
  it('names the instance and defaults to a single restart', () => {
    expect(restartWarning('office')).toContain('office')
    expect(restartWarning('office')).not.toContain('more than once')
    expect(restartWarning('office')).not.toContain('each time')
  })

  it('mentions repeated restarts when requested', () => {
    expect(restartWarning('office', true)).toContain('more than once')
  })
})
