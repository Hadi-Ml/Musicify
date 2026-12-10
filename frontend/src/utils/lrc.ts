export interface TimedLyricLine {
  timeMs: number
  text: string
}

const LINE_TIMESTAMP = /\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]/g
const WORD_TAG = /<\d{1,3}:\d{2}(?:[.:]\d{1,3})?>/g
const METADATA_LINE = /^\s*\[[a-zA-Z]+:/

function timestampMs(minutes: string, seconds: string, fraction?: string): number {
  const ms = fraction ? Number(fraction.padEnd(3, '0').slice(0, 3)) : 0
  return Number(minutes) * 60_000 + Number(seconds) * 1000 + ms
}

/**
 * Minimal LRC reader used by the persistent player for a one-line preview.
 * The full lyric editor still uses Lyrica; this only needs line starts and text.
 */
export function parseTimedLyrics(content: string): TimedLyricLine[] {
  const lines: TimedLyricLine[] = []

  for (const raw of content.split(/\r?\n|\r/)) {
    if (!raw.trim() || METADATA_LINE.test(raw)) continue

    const stamps = [...raw.matchAll(LINE_TIMESTAMP)]
    if (stamps.length === 0) continue

    const last = stamps.at(-1)
    if (!last || last.index === undefined) continue

    const text = raw
      .slice(last.index + last[0].length)
      .replace(WORD_TAG, '')
      .trim()

    for (const stamp of stamps) {
      lines.push({
        timeMs: timestampMs(stamp[1] ?? '0', stamp[2] ?? '00', stamp[3]),
        text,
      })
    }
  }

  return lines.sort((a, b) => a.timeMs - b.timeMs)
}

/** Text of the last lyric line that started at or before `timeMs`. */
export function lyricLineAt(lines: TimedLyricLine[], timeMs: number): string {
  let low = 0
  let high = lines.length - 1
  let found = -1

  while (low <= high) {
    const mid = Math.floor((low + high) / 2)
    const line = lines[mid]
    if (!line) break
    if (line.timeMs <= timeMs) {
      found = mid
      low = mid + 1
    } else {
      high = mid - 1
    }
  }

  return found >= 0 ? (lines[found]?.text ?? '') : ''
}
