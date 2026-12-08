/** Round to the centisecond precision used by LRC timestamps. */
export function roundToCentisecond(ms: number): number {
  return Math.round(ms / 10) * 10
}

/** `123456` -> `02:03.45`. Negative/invalid values render as `00:00.00`. */
export function formatTimestamp(ms: number): string {
  const safe = Number.isFinite(ms) ? Math.max(0, roundToCentisecond(ms)) : 0
  const totalSeconds = Math.floor(safe / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  const centiseconds = Math.floor((safe % 1000) / 10)
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}.${String(
    centiseconds,
  ).padStart(2, '0')}`
}

/**
 * Parse an editor timestamp. Accepts `mm:ss.xx`, `[mm:ss.xxx]`, `mm:ss:xx`
 * and plain seconds (`12.34`). Returns milliseconds or null.
 */
export function parseTimestamp(input: string): number | null {
  const value = input.trim()
  if (!value) return null

  const bracketed = /^\[?(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]?$/.exec(value)
  if (bracketed) {
    const minutes = Number(bracketed[1])
    const seconds = Number(bracketed[2])
    const fraction = (bracketed[3] ?? '').padEnd(3, '0').slice(0, 3)
    const ms = minutes * 60_000 + seconds * 1000 + Number(fraction || 0)
    return Number.isFinite(ms) ? ms : null
  }

  const secondsOnly = /^(\d{1,4}(?:\.\d{1,3})?)$/.exec(value)
  if (secondsOnly) {
    const ms = Math.round(Number(secondsOnly[1]) * 1000)
    return Number.isFinite(ms) ? ms : null
  }

  return null
}

/** `123456` -> `2:03`, used for transport clocks (not LRC timestamps). */
export function formatClock(ms: number): string {
  const safe = Number.isFinite(ms) ? Math.max(0, ms) : 0
  const totalSeconds = Math.floor(safe / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${minutes}:${String(seconds).padStart(2, '0')}`
}

/**
 * Keep a line timestamp strictly between its neighbours. This is editor
 * policy, not lyric parsing: LRC playback relies on sorted timestamps, so an
 * edit that would cross a neighbour is clamped instead of corrupting the file.
 */
export function clampLineTime(
  desiredMs: number,
  previousMs: number,
  nextMs: number,
  minMs = 0,
  maxMs = Number.MAX_SAFE_INTEGER,
): number {
  const low = Math.max(minMs, previousMs + 1)
  const high = Math.min(maxMs, nextMs - 1)
  if (high < low) return low
  return Math.min(Math.max(roundToCentisecond(desiredMs), low), high)
}
