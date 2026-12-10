import type { LyricaData } from 'lyrica'
import { describe, expect, it } from 'vitest'

import {
  applySnapshotInPlace,
  applyTimesInPlace,
  buildEditorLines,
  cloneSnapshot,
  insertLine,
  patchLineStart,
  removeLine,
  serializeLrc,
  splitIntoWordSlots,
  updateLineText,
  validateSnapshot,
  validateTimes,
} from './lyricsPatch'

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

describe('line text editing', () => {
  it('splits edited text into the existing number of word slots', () => {
    expect(splitIntoWordSlots('Hello brave world', 2)).toEqual(['Hello ', 'brave world'])
    expect(splitIntoWordSlots('One', 3)).toEqual(['One', '', ''])
    expect(splitIntoWordSlots('  spaced text ', 2).join('')).toBe('  spaced text ')
  })

  it('keeps a single word slot when text gains more words', () => {
    expect(splitIntoWordSlots('Hello brave world', 1)).toEqual(['Hello brave world'])
    expect(splitIntoWordSlots('  Hello brave', 1)).toEqual(['  Hello brave'])
  })

  it('updates line-level text in place', () => {
    const data = lineData([1_000, 5_000])
    expect(updateLineText(data, 0, 'Changed')).toBe(true)
    expect(data.lines[0]).toBe('Changed')
    expect(data.times).toEqual([1_000, 5_000])
  })

  it('keeps enhanced word slots and timestamps stable', () => {
    const data = wordData()
    expect(updateLineText(data, 0, 'Hello brave world')).toBe(true)
    expect(data.lines[0]).toEqual(['Hello ', 'brave world'])
    expect(data.times).toEqual([1_000, 1_000, 2_500, 5_000, 5_000, 6_000])
  })
})

describe('insertLine / removeLine', () => {
  it('inserts and removes a line-level row', () => {
    const data = lineData([1_000, 5_000])
    const inserted = insertLine(data, 0, 'Middle', 3_000, 10_000)
    expect(inserted).toEqual({ index: 1, startMs: 3_000 })
    expect(data.lines).toEqual(['line 0', 'Middle', 'line 1'])
    expect(data.times).toEqual([1_000, 3_000, 5_000])

    expect(removeLine(data, 1)).toBe(true)
    expect(data.lines).toEqual(['line 0', 'line 1'])
    expect(data.times).toEqual([1_000, 5_000])
  })

  it('keeps enhanced word blocks and line counts consistent', () => {
    const data = wordData()
    const inserted = insertLine(data, 0, 'Middle', 3_000, 10_000)
    expect(inserted).toEqual({ index: 1, startMs: 3_000 })
    expect(data.times).toEqual([1_000, 1_000, 2_500, 3_000, 3_000, 5_000, 5_000, 6_000])
    expect(data.linesCounts).toEqual([0, 3, 5])

    expect(removeLine(data, 1)).toBe(true)
    expect(data.times).toEqual([1_000, 1_000, 2_500, 5_000, 5_000, 6_000])
    expect(data.linesCounts).toEqual([0, 3])
  })

  it('refuses to delete the final line', () => {
    const data = lineData([1_000])
    expect(removeLine(data, 0)).toBe(false)
    expect(data.lines).toHaveLength(1)
  })
})

describe('serializeLrc', () => {
  it('writes line-level timestamps and text', () => {
    expect(serializeLrc(lineData([1_000, 5_000]))).toBe('[00:01.00]line 0\n[00:05.00]line 1')
  })

  it('restores enhanced word timestamps', () => {
    expect(serializeLrc(wordData())).toBe(
      '[00:01.00]<00:01.00>Hello <00:02.50>world \n[00:05.00]<00:05.00>Second <00:06.00>line',
    )
  })
})

describe('snapshot restore', () => {
  it('round-trips the complete lyric structure', () => {
    const data = wordData()
    const snapshot = cloneSnapshot(data)
    const timesReference = data.times

    expect(updateLineText(data, 0, 'Changed text')).toBe(true)
    expect(insertLine(data, 0, 'Extra', 3_000, 10_000)).not.toBeNull()
    expect(applySnapshotInPlace(data, snapshot)).toBe(true)

    expect(data.times).toBe(timesReference)
    expect(data.lines).toEqual(wordData().lines)
    expect(data.linesCounts).toEqual([0, 3])
    expect(data.times).toEqual([1_000, 1_000, 2_500, 5_000, 5_000, 6_000])
  })

  it('rejects snapshots whose counts do not match the timestamp blocks', () => {
    expect(
      validateSnapshot({
        lines: [['only one word']],
        linesCounts: [0],
        times: [1_000],
      }),
    ).toBe(false)
    expect(
      validateSnapshot({
        lines: [['a', 'b']],
        linesCounts: [0],
        times: [1_000, 1_000, 2_000],
      }),
    ).toBe(true)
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
