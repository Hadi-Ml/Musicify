import { describe, expect, it } from 'vitest'

import type { LyricsCandidate } from '@/types/lyrics'
import {
  detectLyricsFormat,
  isFullyWordTimed,
  normalizeLrc,
  pickBestLyrics,
  rankLyricsCandidates,
  stripWordTags,
} from './lyricsFormat'

const LINE_LRC = `[00:01.00] First line
[00:05.00] Second line`

const ENHANCED_LRC = `[00:01.00]<00:01.00>Hello <00:01.50>world
[00:05.00]<00:05.00>Second <00:05.40>line`

describe('detectLyricsFormat', () => {
  it('detects standard LRC', () => {
    expect(detectLyricsFormat(LINE_LRC)).toBe('lrc')
  })

  it('detects fully word-timed enhanced LRC', () => {
    expect(isFullyWordTimed(ENHANCED_LRC)).toBe(true)
    expect(detectLyricsFormat(ENHANCED_LRC)).toBe('enhanced-lrc')
  })

  it('treats mixed line/word files as line-level', () => {
    const mixed = `[00:01.00]<00:01.00>Hello
[00:05.00]Plain line`
    expect(isFullyWordTimed(mixed)).toBe(false)
    expect(detectLyricsFormat(mixed)).toBe('lrc')
  })

  it('treats text without timestamps as plain', () => {
    expect(detectLyricsFormat('Just some words\nwithout timing')).toBe('plain')
    expect(detectLyricsFormat('   ')).toBe('plain')
  })

  it('ignores empty timed lines and metadata', () => {
    const withGap = `[ti:Demo]
[00:01.00]<00:01.00>Hello
[00:03.00] `
    expect(detectLyricsFormat(withGap)).toBe('enhanced-lrc')
  })
})

describe('normalizeLrc', () => {
  it('removes provider padding after timestamps and trailing spaces', () => {
    expect(normalizeLrc('[00:01.00]   Hello  \r\n[00:02.00]World   ')).toBe(
      '[00:01.00]Hello\n[00:02.00]World',
    )
  })
})

describe('stripWordTags', () => {
  it('keeps line timestamps while removing word tags', () => {
    expect(stripWordTags('[00:01.00]<00:01.00>Hello <00:01.50>world')).toBe('[00:01.00]Hello world')
  })
})

describe('candidate ranking', () => {
  const candidates: LyricsCandidate[] = [
    { content: 'plain', format: 'plain', provider: 'a', providerLabel: 'A' },
    { content: 'line', format: 'lrc', provider: 'b', providerLabel: 'B' },
    { content: 'word', format: 'enhanced-lrc', provider: 'c', providerLabel: 'C' },
  ]

  it('prefers word-timed, then line-timed, then plain', () => {
    expect(rankLyricsCandidates(candidates).map((candidate) => candidate.format)).toEqual([
      'enhanced-lrc',
      'lrc',
      'plain',
    ])
    expect(pickBestLyrics(candidates)?.provider).toBe('c')
  })

  it('returns null for an empty set', () => {
    expect(pickBestLyrics([])).toBeNull()
  })
})
