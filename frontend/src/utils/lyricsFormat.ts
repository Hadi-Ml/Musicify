import type { LyricFormat, LyricsCandidate } from '@/types/lyrics'

// Detection only — parsing is delegated to Lyrica.
const LINE_TIMESTAMP = /\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]/
const LINE_TIMESTAMP_GLOBAL = /\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]/g
const WORD_TIMESTAMP = /<(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?>/
const WORD_TIMESTAMP_GLOBAL = /<(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?>/g
const METADATA_LINE = /^\s*\[[a-zA-Z]+:/

function textAfterLastTimestamp(line: string): string {
  const matches = [...line.matchAll(LINE_TIMESTAMP_GLOBAL)]
  const last = matches.at(-1)
  if (!last || last.index === undefined) return line
  return line.slice(last.index + last[0].length)
}

/**
 * Enhanced LRC is only usable in word mode when every timed lyric line is
 * word-tagged. Lyrica's advanced parser assumes a uniform file, so mixed
 * files are deliberately treated as line-level.
 */
export function isFullyWordTimed(content: string): boolean {
  let sawTimedLine = false

  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim()
    if (!line || METADATA_LINE.test(line)) continue

    if (!LINE_TIMESTAMP.test(line)) return false

    const text = textAfterLastTimestamp(line)
    if (!text.trim()) continue // instrumental gap / empty timed line

    sawTimedLine = true
    if (!WORD_TIMESTAMP.test(text)) return false
  }

  return sawTimedLine
}

export function detectLyricsFormat(content: string): LyricFormat {
  if (!content.trim()) return 'plain'
  if (!LINE_TIMESTAMP.test(content)) return 'plain'
  return isFullyWordTimed(content) ? 'enhanced-lrc' : 'lrc'
}

/** Remove the leading space many providers insert after each timestamp. */
export function normalizeLrc(content: string): string {
  return content
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .map((line) => line.replace(/^(\[[^\]]*\])[ \t]+/, '$1').replace(/[ \t]+$/, ''))
    .join('\n')
    .trim()
}

/** Fallback for mixed files: keep the line timestamps, drop word tags. */
export function stripWordTags(content: string): string {
  return content
    .replace(WORD_TIMESTAMP_GLOBAL, '')
    .replace(/[ \t]{2,}/g, ' ')
    .replace(/[ \t]+$/gm, '')
}

const FORMAT_SCORE: Record<LyricFormat, number> = {
  'enhanced-lrc': 3,
  lrc: 2,
  plain: 1,
}

/**
 * Provider-independent preference order: word-timed > line-timed > plain.
 * Stable for equal scores so provider order remains meaningful.
 */
export function rankLyricsCandidates<T extends LyricsCandidate>(candidates: readonly T[]): T[] {
  return candidates
    .map((candidate, index) => ({ candidate, index }))
    .sort((a, b) => {
      const byFormat = FORMAT_SCORE[b.candidate.format] - FORMAT_SCORE[a.candidate.format]
      return byFormat !== 0 ? byFormat : a.index - b.index
    })
    .map(({ candidate }) => candidate)
}

export function pickBestLyrics<T extends LyricsCandidate>(candidates: readonly T[]): T | null {
  return rankLyricsCandidates(candidates)[0] ?? null
}
