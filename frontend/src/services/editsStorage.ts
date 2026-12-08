import type { LyricFormat } from '@/types/lyrics'

const STORAGE_PREFIX = 'musicify:edits:v1:'

export interface SavedEdits {
  format: LyricFormat
  times: number[]
  savedAt: number
}

function key(songId: string): string {
  return `${STORAGE_PREFIX}${songId}`
}

export function readSavedEdits(songId: string): SavedEdits | null {
  try {
    const raw = window.localStorage.getItem(key(songId))
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return null

    const { format, times, savedAt } = parsed as Partial<SavedEdits>
    if (format !== 'enhanced-lrc' && format !== 'lrc') return null
    if (!Array.isArray(times) || !times.every((value) => typeof value === 'number')) return null

    return {
      format,
      times,
      savedAt: typeof savedAt === 'number' ? savedAt : 0,
    }
  } catch {
    return null
  }
}

export function writeSavedEdits(songId: string, format: LyricFormat, times: number[]): void {
  try {
    const payload: SavedEdits = { format, times: [...times], savedAt: Date.now() }
    window.localStorage.setItem(key(songId), JSON.stringify(payload))
  } catch {
    // Storage might be disabled (private mode / quota); editing still works in memory.
  }
}

export function clearSavedEdits(songId: string): void {
  try {
    window.localStorage.removeItem(key(songId))
  } catch {
    // Ignore storage failures.
  }
}
