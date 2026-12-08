import type { LyricaData } from 'lyrica'

import { clampLineTime } from '@/utils/time'

export interface EditorLine {
  index: number
  startMs: number
  endMs: number
  originalStartMs: number
  text: string
  wordCount: number
}

export interface PatchResult {
  startMs: number
  endMs: number
  changed: boolean
}

export function isAdvancedData(data: LyricaData): boolean {
  return data.linesCounts.length > 0 && Array.isArray(data.lines[0])
}

function lineStartIndex(data: LyricaData, index: number): number {
  return isAdvancedData(data) ? (data.linesCounts[index] ?? index) : index
}

function lineEndIndex(data: LyricaData, index: number): number {
  if (!isAdvancedData(data)) return index + 1
  return data.linesCounts[index + 1] ?? data.times.length
}

function nextLineStartMs(data: LyricaData, index: number, durationMs: number): number {
  if (isAdvancedData(data)) {
    const next = data.linesCounts[index + 1]
    return next === undefined
      ? durationMs > 0
        ? durationMs
        : Number.MAX_SAFE_INTEGER
      : (data.times[next] ?? Number.MAX_SAFE_INTEGER)
  }
  return data.times[index + 1] ?? (durationMs > 0 ? durationMs : Number.MAX_SAFE_INTEGER)
}

function previousLineStartMs(data: LyricaData, index: number): number {
  if (index <= 0) return -1
  return data.times[lineStartIndex(data, index - 1)] ?? -1
}

/** Project Lyrica's parsed data into the rows the timing editor needs. */
export function buildEditorLines(data: LyricaData, durationMs: number): EditorLine[] {
  if (data.lines.length === 0) return []

  const advanced = isAdvancedData(data)
  const endFallback = durationMs > 0 ? durationMs : Number.MAX_SAFE_INTEGER

  return data.lines.map((line, index) => {
    const startIdx = lineStartIndex(data, index)
    const endIdx = lineEndIndex(data, index)
    const nextStart = nextLineStartMs(data, index, durationMs)

    return {
      index,
      startMs: data.times[startIdx] ?? 0,
      endMs: nextStart === Number.MAX_SAFE_INTEGER ? endFallback : Math.max(0, nextStart - 1),
      originalStartMs: data.times[startIdx] ?? 0,
      text: (Array.isArray(line) ? line.join('') : line).trim(),
      wordCount: advanced ? Math.max(0, endIdx - startIdx - 1) : 0,
    }
  })
}

/**
 * Move one line's start timestamp (and, for enhanced LRC, its whole word
 * block) while keeping the timestamp array sorted and within the track.
 *
 * Mutates `data.times` in place: Lyrica keeps a reference to this array and
 * reads it from its 10 ms sync loop, so the running player updates instantly.
 */
export function patchLineStart(
  data: LyricaData,
  index: number,
  desiredMs: number,
  durationMs: number,
): PatchResult {
  const times = data.times
  if (index < 0 || index >= data.lines.length || times.length === 0) {
    return { startMs: 0, endMs: 0, changed: false }
  }

  if (!isAdvancedData(data)) {
    const previous = previousLineStartMs(data, index)
    const next = nextLineStartMs(data, index, durationMs)
    const startMs = clampLineTime(desiredMs, previous, next)
    const changed = times[index] !== startMs
    times[index] = startMs
    return { startMs, endMs: Math.max(startMs, next - 1), changed }
  }

  const startIdx = lineStartIndex(data, index)
  const endIdx = lineEndIndex(data, index)
  const blockStart = times[startIdx]
  const blockEnd = times[Math.max(startIdx, endIdx - 1)]
  if (blockStart === undefined || blockEnd === undefined) {
    return { startMs: 0, endMs: 0, changed: false }
  }

  const blockLength = Math.max(0, blockEnd - blockStart)
  const previous = previousLineStartMs(data, index)
  const next = nextLineStartMs(data, index, durationMs)
  const latestStart = next - blockLength - 1

  if (latestStart < previous + 1) {
    return {
      startMs: blockStart,
      endMs: Math.max(blockStart, next - 1),
      changed: false,
    }
  }

  const startMs = clampLineTime(desiredMs, previous, latestStart + 1)
  const delta = startMs - blockStart

  if (delta !== 0) {
    for (let i = startIdx; i < endIdx; i += 1) {
      const value = times[i]
      // Shift the block rigidly: keeps intra-line word timing intact.
      if (value !== undefined) times[i] = value + delta
    }
  }

  return {
    startMs,
    endMs: Math.max(startMs, next - 1),
    changed: delta !== 0,
  }
}

/** Reject saved edits that no longer match the parsed lyric or sort order. */
export function validateTimes(times: unknown, expectedLength: number): times is number[] {
  if (!Array.isArray(times) || times.length !== expectedLength || expectedLength === 0) return false

  let previous = -1
  for (const value of times) {
    if (typeof value !== 'number' || !Number.isFinite(value) || value < 0 || value < previous) {
      return false
    }
    previous = value
  }
  return true
}

/** Replace the live timestamp array, keeping Lyrica's reference intact. */
export function applyTimesInPlace(data: LyricaData, nextTimes: readonly number[]): boolean {
  if (!validateTimes(nextTimes, data.times.length)) return false
  for (let i = 0; i < data.times.length; i += 1) {
    const value = nextTimes[i]
    if (value !== undefined) data.times[i] = value
  }
  return true
}

/**
 * Lyrica's built-in click-to-seek reads `data-time` from each rendered line,
 * so keep those attributes in sync after an edit or a persisted restore.
 */
export function updateDomLineTimes(container: HTMLElement, data: LyricaData): void {
  const nodes = container.querySelectorAll<HTMLElement>('.lyric')
  nodes.forEach((node, index) => {
    if (index >= data.lines.length) return
    const start = data.times[lineStartIndex(data, index)]
    if (start !== undefined) node.dataset.time = String(Math.round(start))
  })
}
