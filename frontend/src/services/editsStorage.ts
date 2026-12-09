import type { LyricFormat } from '@/types/lyrics'

const STORAGE_PREFIX = 'musicify:edits:v1:'
const STORAGE_PREFIX_V2 = 'musicify:edits:v2:'

export interface SavedLyricsData {
  lines: string[] | string[][]
  linesCounts: number[]
  times: number[]
}

export interface SavedEditsV1 {
  version: 1
  format: LyricFormat
  times: number[]
  savedAt: number
}

export interface SavedEditsV2 extends SavedLyricsData {
  version: 2
  format: LyricFormat
  savedAt: number
}

export type SavedEdits = SavedEditsV1 | SavedEditsV2

function key(songId: string): string {
  return `${STORAGE_PREFIX}${songId}`
}

function keyV2(songId: string): string {
  return `${STORAGE_PREFIX_V2}${songId}`
}

function isNumberArray(value: unknown): value is number[] {
  return Array.isArray(value) && value.every((item) => typeof item === 'number')
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === 'string')
}

function isWordArray(value: unknown): value is string[][] {
  return (
    Array.isArray(value) &&
    value.length > 0 &&
    value.every((line) => isStringArray(line) && line.length > 0)
  )
}

function parseV2(raw: string): SavedEditsV2 | null {
  const parsed: unknown = JSON.parse(raw)
  if (!parsed || typeof parsed !== 'object') return null

  const { version, format, lines, linesCounts, times, savedAt } = parsed as Partial<SavedEditsV2>
  if (version !== 2) return null
  if (format !== 'enhanced-lrc' && format !== 'lrc') return null
  if (!isNumberArray(times) || !isNumberArray(linesCounts)) return null
  if (!isStringArray(lines) && !isWordArray(lines)) return null
  if (lines.length !== times.length && !isWordArray(lines)) return null

  return {
    version: 2,
    format,
    lines,
    linesCounts,
    times,
    savedAt: typeof savedAt === 'number' ? savedAt : 0,
  }
}

function parseV1(raw: string): SavedEditsV1 | null {
  const parsed: unknown = JSON.parse(raw)
  if (!parsed || typeof parsed !== 'object') return null

  const { format, times, savedAt } = parsed as Partial<SavedEditsV1>
  if (format !== 'enhanced-lrc' && format !== 'lrc') return null
  if (!isNumberArray(times)) return null

  return {
    version: 1,
    format,
    times,
    savedAt: typeof savedAt === 'number' ? savedAt : 0,
  }
}

/** Read the newest schema, falling back to the times-only v1 payload. */
export function readSavedEdits(songId: string): SavedEdits | null {
  try {
    const v2 = window.localStorage.getItem(keyV2(songId))
    if (v2) {
      const parsed = parseV2(v2)
      if (parsed) return parsed
    }

    const v1 = window.localStorage.getItem(key(songId))
    if (!v1) return null
    return parseV1(v1)
  } catch {
    return null
  }
}

export function writeSavedEdits(songId: string, format: LyricFormat, data: SavedLyricsData): void {
  try {
    const payload: SavedEditsV2 = {
      version: 2,
      format,
      lines: data.lines.map((line) =>
        Array.isArray(line) ? [...line] : line,
      ) as SavedLyricsData['lines'],
      linesCounts: [...data.linesCounts],
      times: [...data.times],
      savedAt: Date.now(),
    }
    window.localStorage.setItem(keyV2(songId), JSON.stringify(payload))
    window.localStorage.removeItem(key(songId))
  } catch {
    // Storage might be disabled (private mode / quota); editing still works in memory.
  }
}

export function clearSavedEdits(songId: string): void {
  try {
    window.localStorage.removeItem(keyV2(songId))
    window.localStorage.removeItem(key(songId))
  } catch {
    // Ignore storage failures.
  }
}
