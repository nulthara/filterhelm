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
