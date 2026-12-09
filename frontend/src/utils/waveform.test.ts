import { describe, expect, it } from 'vitest'

import { computePeaks, resamplePeaks, WAVEFORM_BUCKETS } from './waveform'

describe('computePeaks', () => {
  it('produces the requested number of normalised buckets', () => {
    const samples = new Float32Array([1, -1, 0, 0.25, -0.25, 0])
    const peaks = computePeaks(samples, 2)
    expect(peaks).toHaveLength(2)
    expect(peaks[0]).toBeCloseTo(1, 4)
    expect(peaks[1]).toBeCloseTo(0.5, 4)
  })

  it('returns silence as zeroes', () => {
    const peaks = computePeaks(new Float32Array(64), 8)
    expect(peaks).toEqual(new Array(8).fill(0))
  })

  it('uses the default bucket count', () => {
    expect(computePeaks(new Float32Array(16))).toHaveLength(WAVEFORM_BUCKETS)
  })
})

describe('resamplePeaks', () => {
  it('reduces peaks to the visible bar count', () => {
    expect(resamplePeaks([0, 1, 0.5, 0], 2)).toEqual([1, 0.5])
  })

  it('handles empty input and zero bars', () => {
    expect(resamplePeaks([], 4)).toEqual([0, 0, 0, 0])
    expect(resamplePeaks([1, 2], 0)).toEqual([])
  })
})
