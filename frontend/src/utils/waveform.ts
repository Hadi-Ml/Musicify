/** Number of peak buckets shared by the extraction cache and the canvas. */
export const WAVEFORM_BUCKETS = 1200

function percentile(values: number[], fraction: number): number {
  if (values.length === 0) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const index = Math.min(sorted.length - 1, Math.max(0, Math.floor(sorted.length * fraction)))
  return sorted[index] ?? 0
}

/**
 * Reduce decoded audio samples to normalised peak buckets.
 *
 * The 98th percentile is used as the reference level so a single loud transient
 * does not flatten the rest of the waveform. A square root curve lifts quieter
 * passages enough to stay visible on a dark timeline.
 */
export function computePeaks(samples: Float32Array, buckets = WAVEFORM_BUCKETS): number[] {
  const count = Math.max(0, Math.floor(buckets))
  if (count === 0) return []
  if (samples.length === 0) return new Array<number>(count).fill(0)

  const peaks = new Array<number>(count).fill(0)
  const step = samples.length / count

  for (let bucket = 0; bucket < count; bucket += 1) {
    const start = Math.floor(bucket * step)
    const end = Math.min(samples.length, Math.max(start + 1, Math.floor((bucket + 1) * step)))
    let peak = 0
    for (let index = start; index < end; index += 1) {
      const value = Math.abs(samples[index] ?? 0)
      if (value > peak) peak = value
    }
    peaks[bucket] = peak
  }

  const reference = percentile(peaks, 0.98)
  const scale = reference > 0.001 ? 1 / reference : 1
  return peaks.map((peak) => Math.min(1, Math.sqrt(Math.max(0, peak * scale))))
}

/** Downsample extracted peaks to the number of bars that fit the canvas. */
export function resamplePeaks(peaks: readonly number[], bars: number): number[] {
  if (bars <= 0) return []
  if (peaks.length === 0) return new Array<number>(bars).fill(0)
  if (peaks.length === bars) return [...peaks]

  const result = new Array<number>(bars).fill(0)
  const step = peaks.length / bars
  for (let bar = 0; bar < bars; bar += 1) {
    const start = Math.floor(bar * step)
    const end = Math.min(peaks.length, Math.max(start + 1, Math.floor((bar + 1) * step)))
    let peak = 0
    for (let index = start; index < end; index += 1) {
      const value = peaks[index] ?? 0
      if (value > peak) peak = value
    }
    result[bar] = peak
  }
  return result
}
