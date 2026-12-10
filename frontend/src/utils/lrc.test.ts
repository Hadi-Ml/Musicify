import { describe, expect, it } from 'vitest'

import { lyricLineAt, parseTimedLyrics } from './lrc'

const CONTENT = [
  '[ar:Demo Artist]',
  '[00:12.50]First line',
  '[00:20.00][00:40.000]Chorus',
  '[00:30.50]<00:30.50>Last <00:31.00>word',
].join('\n')

describe('parseTimedLyrics', () => {
  it('skips metadata and sorts every timestamped line', () => {
    expect(parseTimedLyrics(CONTENT)).toEqual([
      { timeMs: 12_500, text: 'First line' },
      { timeMs: 20_000, text: 'Chorus' },
      { timeMs: 30_500, text: 'Last word' },
      { timeMs: 40_000, text: 'Chorus' },
    ])
  })

  it('ignores untimed text and blank lines', () => {
    expect(parseTimedLyrics('\nplain text\n\n')).toEqual([])
  })
})

describe('lyricLineAt', () => {
  const lines = parseTimedLyrics(CONTENT)

  it('returns the last line that started before the time', () => {
    expect(lyricLineAt(lines, 0)).toBe('')
    expect(lyricLineAt(lines, 12_500)).toBe('First line')
    expect(lyricLineAt(lines, 25_000)).toBe('Chorus')
    expect(lyricLineAt(lines, 45_000)).toBe('Chorus')
  })
})
