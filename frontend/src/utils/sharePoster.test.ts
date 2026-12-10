import { describe, expect, it } from 'vitest'

import { fileStem, firstLyricLine } from './sharePoster'

describe('fileStem', () => {
  it('matches the backend download name', () => {
    expect(fileStem('Night Drive', 'Aurora')).toBe('Aurora - Night Drive')
  })

  it('removes characters a browser or OS rejects', () => {
    expect(fileStem('AC/DC: Live?', 'The Band')).toBe('The Band - AC DC Live')
  })

  it('falls back when the cleaned name is empty', () => {
    expect(fileStem('///')).toBe('Musicify track')
    expect(fileStem('   ')).toBe('Musicify track')
  })
})

describe('firstLyricLine', () => {
  it('strips line and word timestamps', () => {
    expect(firstLyricLine('[00:01.00]<00:01.00>Hello <00:01.50>world')).toBe('Hello world')
  })

  it('skips metadata, blank lines and bare section markers', () => {
    expect(firstLyricLine('[ti:Demo]\n[00:00.00]\n[Chorus]\n[00:02.00]First real line')).toBe(
      'First real line',
    )
  })

  it('keeps an untimed opening line', () => {
    expect(firstLyricLine('Opening line\n[00:01.00]Second line')).toBe('Opening line')
  })

  it('returns an empty string when there is no text', () => {
    expect(firstLyricLine(null)).toBe('')
    expect(firstLyricLine('[00:01.00]')).toBe('')
  })
})
