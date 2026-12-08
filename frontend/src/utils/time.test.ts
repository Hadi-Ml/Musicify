import { describe, expect, it } from 'vitest'

import { clampLineTime, formatClock, formatTimestamp, parseTimestamp } from './time'

describe('formatTimestamp', () => {
  it('formats milliseconds as mm:ss.cc', () => {
    expect(formatTimestamp(0)).toBe('00:00.00')
    expect(formatTimestamp(1234)).toBe('00:01.23')
    expect(formatTimestamp(61_000)).toBe('01:01.00')
    expect(formatTimestamp(3_599_990)).toBe('59:59.99')
  })

  it('handles invalid and negative values safely', () => {
    expect(formatTimestamp(-500)).toBe('00:00.00')
    expect(formatTimestamp(Number.NaN)).toBe('00:00.00')
  })
})

describe('parseTimestamp', () => {
  it('parses editor timestamp variants', () => {
    expect(parseTimestamp('01:02.34')).toBe(62_340)
    expect(parseTimestamp('[00:05.5]')).toBe(5_500)
    expect(parseTimestamp('02:03:45')).toBe(123_450)
    expect(parseTimestamp('12.5')).toBe(12_500)
  })

  it('rejects malformed input', () => {
    expect(parseTimestamp('')).toBeNull()
    expect(parseTimestamp('hello')).toBeNull()
    expect(parseTimestamp('1:2')).toBeNull()
  })
})

describe('clampLineTime', () => {
  it('keeps timestamps strictly between neighbours', () => {
    expect(clampLineTime(3_000, 1_000, 5_000)).toBe(3_000)
    expect(clampLineTime(500, 1_000, 5_000)).toBe(1_001)
    expect(clampLineTime(6_000, 1_000, 5_000)).toBe(4_999)
  })

  it('rounds to centisecond precision', () => {
    expect(clampLineTime(3_004, 1_000, 5_000)).toBe(3_000)
    expect(clampLineTime(3_006, 1_000, 5_000)).toBe(3_010)
  })
})

describe('formatClock', () => {
  it('formats transport clocks', () => {
    expect(formatClock(0)).toBe('0:00')
    expect(formatClock(65_000)).toBe('1:05')
    expect(formatClock(197_333)).toBe('3:17')
  })
})
