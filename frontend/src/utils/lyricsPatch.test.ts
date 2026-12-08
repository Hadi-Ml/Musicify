import type { LyricaData } from 'lyrica'
import { describe, expect, it } from 'vitest'

import { applyTimesInPlace, buildEditorLines, patchLineStart, validateTimes } from './lyricsPatch'

function lineData(times: number[]): LyricaData {
  return {
    lines: times.map((_, index) => `line ${index}`),
    linesCounts: [],
    times,
    metadata: {},
  }
}

function wordData(): LyricaData {
  return {
    lines: [
      ['Hello ', 'world '],
      ['Second ', 'line'],
    ],
    linesCounts: [0, 3],
    times: [1_000, 1_000, 2_500, 5_000, 5_000, 6_000],
    metadata: {},
  }
}

describe('buildEditorLines', () => {
  it('maps line-level data into editable rows', () => {
    const lines = buildEditorLines(lineData([1_000, 5_000]), 10_000)
    expect(lines).toHaveLength(2)
    expect(lines[0]).toMatchObject({ startMs: 1_000, endMs: 4_999, text: 'line 0' })
    expect(lines[1]).toMatchObject({ startMs: 5_000, endMs: 9_999, text: 'line 1' })
  })

  it('exposes word counts for enhanced data', () => {
    const lines = buildEditorLines(wordData(), 10_000)
    expect(lines[0]).toMatchObject({ startMs: 1_000, wordCount: 2, text: 'Hello world' })
    expect(lines[1]).toMatchObject({ startMs: 5_000, wordCount: 2, text: 'Second line' })
  })
})

describe('patchLineStart (line-level)', () => {
  it('moves a timestamp when there is room', () => {
    const data = lineData([1_000, 5_000, 9_000])
    expect(patchLineStart(data, 1, 3_000, 20_000).startMs).toBe(3_000)
    expect(data.times).toEqual([1_000, 3_000, 9_000])
  })

  it('clamps against neighbours', () => {
    const data = lineData([1_000, 5_000, 9_000])
    expect(patchLineStart(data, 1, 100, 20_000).startMs).toBe(1_001)
    expect(patchLineStart(data, 1, 15_000, 20_000).startMs).toBe(8_999)
  })

  it('clamps the last line to the track duration', () => {
    const data = lineData([1_000, 9_000])
    expect(patchLineStart(data, 1, 99_000, 10_000).startMs).toBe(9_999)
  })
})

describe('patchLineStart (word-level)', () => {
  it('shifts the whole word block rigidly', () => {
    const data = wordData()
    const result = patchLineStart(data, 0, 2_000, 10_000)
    expect(result.startMs).toBe(2_000)
    expect(data.times).toEqual([2_000, 2_000, 3_500, 5_000, 5_000, 6_000])
  })

  it('does not let a word block overlap the next line', () => {
    const data = wordData()
    const result = patchLineStart(data, 0, 9_000, 10_000)
    expect(result.startMs).toBe(3_499)
    expect(data.times.slice(0, 3)).toEqual([3_499, 3_499, 4_999])
  })
})

describe('validateTimes / applyTimesInPlace', () => {
  it('accepts sorted non-negative arrays of the right length', () => {
    expect(validateTimes([0, 1_000, 1_000, 2_000], 4)).toBe(true)
  })

  it('rejects bad lengths, negative values and unsorted arrays', () => {
    expect(validateTimes([0, 1_000], 3)).toBe(false)
    expect(validateTimes([0, -1], 2)).toBe(false)
    expect(validateTimes([2_000, 1_000], 2)).toBe(false)
    expect(validateTimes(['0'], 1)).toBe(false)
  })

  it('mutates the live array without replacing its reference', () => {
    const data = lineData([1_000, 2_000])
    const reference = data.times
    expect(applyTimesInPlace(data, [1_500, 2_500])).toBe(true)
    expect(data.times).toBe(reference)
    expect(reference).toEqual([1_500, 2_500])
  })
})
