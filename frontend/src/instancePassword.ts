interface Destination {
  base_url: string
  verify_ssl: boolean
}

export function needsAppPassword(original: Destination, next: Destination): boolean {
  try {
    return new URL(original.base_url).origin !== new URL(next.base_url).origin
      || (original.verify_ssl && !next.verify_ssl)
  } catch {
    return true
  }
}
