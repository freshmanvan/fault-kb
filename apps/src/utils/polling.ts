export function isPendingStatus(status?: string | null) {
  return ['PENDING', 'QUEUED', 'RUNNING', 'PROCESSING', 'ANALYZING', 'CREATED'].includes(status?.toUpperCase() || '')
}

export function wait(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}
