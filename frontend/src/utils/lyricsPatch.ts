import type { LyricaData } from 'lyrica'

import { clampLineTime, formatTimestamp, roundToCentisecond } from '@/utils/time'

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

export type LyricsLines = string[] | string[][]

export interface LyricsSnapshot {
  lines: LyricsLines
  linesCounts: number[]
  times: number[]
}

type LyricsLike = Pick<LyricaData, 'lines' | 'linesCounts' | 'times'>

export function isAdvancedData(data: LyricsLike): boolean {
  return data.linesCounts.length > 0 && Array.isArray(data.lines[0])
}

/** Index into `times` where a rendered line starts. */
export function lineStartIndex(data: LyricsLike, index: number): number {
  return isAdvancedData(data) ? (data.linesCounts[index] ?? index) : index
}

function lineEndIndex(data: LyricsLike, index: number): number {
  if (!isAdvancedData(data)) return index + 1
  return data.linesCounts[index + 1] ?? data.times.length
}

function nextLineStartMs(data: LyricsLike, index: number, durationMs: number): number {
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

function previousLineStartMs(data: LyricsLike, index: number): number {
  if (index <= 0) return -1
  return data.times[lineStartIndex(data, index - 1)] ?? -1
}

export function lineText(data: LyricsLike, index: number): string {
  const line = data.lines[index]
  if (line === undefined) return ''
  return Array.isArray(line) ? line.join('') : line
}

export function cloneLines(lines: LyricsLines): LyricsLines {
  return lines.map((line) => (Array.isArray(line) ? [...line] : line)) as LyricsLines
}

export function cloneSnapshot(data: LyricsLike): LyricsSnapshot {
  return {
    lines: cloneLines(data.lines),
    linesCounts: [...data.linesCounts],
    times: [...data.times],
  }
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

/** Line starts from a saved snapshot, used for the editor's changed-row tint. */
export function snapshotLineStarts(snapshot: LyricsSnapshot): number[] {
  return snapshot.lines.map((_, index) => snapshot.times[lineStartIndex(snapshot, index)] ?? 0)
}

/**
 * Serialise Lyrica's parsed structure back to canonical LRC.
 *
 * Line-level data becomes ``[mm:ss.xx]text``; enhanced data restores the
 * ``<mm:ss.xx>word`` tags from the interleaved timestamp blocks. The result is
 * what gets stored on the server as this user's overlay.
 */
export function serializeLrc(data: LyricsLike): string {
  const advanced = isAdvancedData(data)

  return data.lines
    .map((line, index) => {
      const startIdx = lineStartIndex(data, index)
      const lineStart = data.times[startIdx] ?? 0
      const stamp = `[${formatTimestamp(lineStart)}]`

      if (!advanced) {
        const text = Array.isArray(line) ? line.join('') : line
        return `${stamp}${text}`
      }

      const words = Array.isArray(line) ? line : [String(line)]
      const rendered = words
        .map((word, wordIndex) => {
          const wordStart = data.times[startIdx + 1 + wordIndex] ?? lineStart
          return `<${formatTimestamp(wordStart)}>${word}`
        })
        .join('')
      return `${stamp}${rendered}`
    })
    .join('\n')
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

/**
 * Split edited text into exactly `count` word slots. Enhanced LRC maps each
 * rendered word to a timestamp, so keeping the slot count stable keeps the
 * running Lyrica sync loop valid even when the user types a different number
 * of words.
 */
export function splitIntoWordSlots(text: string, count: number): string[] {
  const slots = Math.max(1, Math.floor(count))
  if (text.length === 0) return new Array<string>(slots).fill('')

  const leading = /^\s*/.exec(text)?.[0] ?? ''
  const body = text.slice(leading.length)
  const tokens = body.match(/\S+\s*/g) ?? []

  if (tokens.length === 0) {
    return new Array<string>(slots).fill('').map((_, index) => (index === 0 ? text : ''))
  }

  if (tokens.length <= slots) {
    const result = [...tokens]
    while (result.length < slots) result.push('')
    result[0] = leading + (result[0] ?? '')
    return result
  }

  if (slots === 1) return [leading + tokens.join('')]

  const head = tokens.slice(0, slots - 1)
  const tail = tokens.slice(slots - 1).join('')
  head[0] = leading + (head[0] ?? '')
  return [...head, tail]
}

/** Update a line's text without changing its timestamp block. */
export function updateLineText(data: LyricaData, index: number, text: string): boolean {
  const line = data.lines[index]
  if (line === undefined) return false

  const next = text.replace(/\r?\n/g, ' ').trim()
  if (Array.isArray(line)) {
    const words = splitIntoWordSlots(next, line.length)
    line.splice(0, line.length, ...words)
  } else {
    data.lines[index] = next
  }
  return true
}

function recomputeLineCounts(data: LyricaData): void {
  if (!isAdvancedData(data)) {
    data.linesCounts.splice(0, data.linesCounts.length)
    return
  }

  const counts: number[] = []
  let offset = 0
  for (const line of data.lines as string[][]) {
    counts.push(offset)
    offset += 1 + line.length
  }
  data.linesCounts.splice(0, data.linesCounts.length, ...counts)
}

export interface InsertLineResult {
  index: number
  startMs: number
}

/**
 * Insert a new line after `afterIndex` (-1 inserts at the top). The timestamp
 * is clamped between the surrounding lines; adding is rejected when there is
 * literally no millisecond of room.
 */
export function insertLine(
  data: LyricaData,
  afterIndex: number,
  text: string,
  desiredMs: number,
  durationMs: number,
): InsertLineResult | null {
  const advanced = isAdvancedData(data)
  const insertIndex = Math.min(Math.max(afterIndex + 1, 0), data.lines.length)
  const previous = advanced
    ? insertIndex > 0
      ? (data.times[lineEndIndex(data, insertIndex - 1) - 1] ?? -1)
      : -1
    : insertIndex > 0
      ? (data.times[lineStartIndex(data, insertIndex - 1)] ?? -1)
      : -1
  const next =
    insertIndex < data.lines.length
      ? (data.times[lineStartIndex(data, insertIndex)] ?? Number.MAX_SAFE_INTEGER)
      : durationMs > 0
        ? durationMs
        : Number.MAX_SAFE_INTEGER

  const low = previous + 1
  const high = next - 1
  if (high < low) return null

  const requested = Number.isFinite(desiredMs) ? desiredMs : low + (high - low) / 2
  const startMs = Math.min(Math.max(roundToCentisecond(requested), low), high)
  const cleanText = text.replace(/\r?\n/g, ' ').trim() || 'New line'
  const lines = data.lines as Array<string | string[]>

  if (advanced) {
    const timeIndex =
      insertIndex < data.lines.length ? lineStartIndex(data, insertIndex) : data.times.length
    data.times.splice(timeIndex, 0, startMs, startMs)
    lines.splice(insertIndex, 0, [cleanText])
    recomputeLineCounts(data)
  } else {
    data.times.splice(insertIndex, 0, startMs)
    lines.splice(insertIndex, 0, cleanText)
  }

  return { index: insertIndex, startMs }
}

/** Remove a line and its timestamp block, keeping at least one line. */
export function removeLine(data: LyricaData, index: number): boolean {
  if (index < 0 || index >= data.lines.length || data.lines.length <= 1) return false

  const advanced = isAdvancedData(data)
  const lines = data.lines as Array<string | string[]>

  if (advanced) {
    const startIdx = lineStartIndex(data, index)
    const endIdx = lineEndIndex(data, index)
    data.times.splice(startIdx, Math.max(1, endIdx - startIdx))
    lines.splice(index, 1)
    recomputeLineCounts(data)
  } else {
    data.times.splice(index, 1)
    lines.splice(index, 1)
  }
  return true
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

/** Structural validation for a complete saved snapshot (v2). */
export function validateSnapshot(snapshot: LyricsSnapshot): boolean {
  if (snapshot.lines.length === 0 || snapshot.times.length === 0) return false
  if (!validateTimes(snapshot.times, snapshot.times.length)) return false

  const advanced = snapshot.linesCounts.length > 0
  if (advanced) {
    if (!snapshot.lines.every((line) => Array.isArray(line))) return false
    if (snapshot.linesCounts.length !== snapshot.lines.length) return false

    let offset = 0
    for (let index = 0; index < snapshot.lines.length; index += 1) {
      const line = snapshot.lines[index]
      if (!Array.isArray(line) || line.length === 0) return false
      if (!line.every((word) => typeof word === 'string')) return false
      if (snapshot.linesCounts[index] !== offset) return false
      offset += 1 + line.length
    }
    if (offset !== snapshot.times.length) return false
  } else {
    if (!snapshot.lines.every((line) => typeof line === 'string')) return false
    if (snapshot.lines.length !== snapshot.times.length) return false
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

/** Replace the complete lyric structure in place after restoring saved edits. */
export function applySnapshotInPlace(data: LyricaData, snapshot: LyricsSnapshot): boolean {
  if (!validateSnapshot(snapshot)) return false

  const lines = data.lines as Array<string | string[]>
  data.times.splice(0, data.times.length, ...snapshot.times)
  data.linesCounts.splice(0, data.linesCounts.length, ...snapshot.linesCounts)
  lines.splice(0, lines.length, ...cloneLines(snapshot.lines))
  return true
}

/**
 * Rebuild Lyrica's rendered lyric nodes after a structural edit. Lyrica keeps
 * its event listeners on the container, so replacing its children is safe and
 * keeps the instance (and its 10 ms interval) alive.
 */
export function renderLyricsDom(container: HTMLElement, data: LyricaData): void {
  const fragment = document.createDocumentFragment()
  const advanced = isAdvancedData(data)

  data.lines.forEach((line, index) => {
    const element = document.createElement(advanced ? 'div' : 'p')
    element.classList.add('lyric')
    element.setAttribute('index', String(index))

    const start = data.times[lineStartIndex(data, index)]
    if (start !== undefined) element.setAttribute('data-time', String(Math.round(start)))

    if (advanced && Array.isArray(line)) {
      for (const word of line) {
        const span = document.createElement('p')
        span.textContent = word
        element.appendChild(span)
      }
    } else {
      element.textContent = Array.isArray(line) ? line.join('') : line
    }
    fragment.appendChild(element)
  })

  container.replaceChildren(fragment)
}

/** Re-apply the active-line class after a full DOM rebuild. */
export function paintActiveLine(container: HTMLElement, index: number): void {
  const nodes = container.querySelectorAll<HTMLElement>('.lyric')
  nodes.forEach((node, nodeIndex) => {
    node.classList.toggle('active', nodeIndex === index)
    node.classList.toggle('passed', index >= 0 && nodeIndex < index)
  })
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
