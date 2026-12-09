import { watch } from 'vue'

import { usePlayerStore } from '@/stores/player'
import { computePeaks, WAVEFORM_BUCKETS } from '@/utils/waveform'

const peakCache = new Map<string, number[]>()

async function decodePeaks(url: string): Promise<number[]> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`Waveform audio request failed (${response.status})`)

  const buffer = await response.arrayBuffer()
  if (typeof OfflineAudioContext === 'undefined') {
    throw new Error('Web Audio is unavailable')
  }

  // Decode at a low sample rate: peaks are all we need, and this keeps a
  // four-minute stereo track well under 10 MB of temporary audio memory.
  const context = new OfflineAudioContext(1, 1, 8000)
  const audio = await context.decodeAudioData(buffer)
  if (audio.numberOfChannels === 0) return new Array<number>(WAVEFORM_BUCKETS).fill(0)

  return computePeaks(audio.getChannelData(0), WAVEFORM_BUCKETS)
}

/**
 * Extract timeline peaks for the current audio URL. Results are cached by URL,
 * so switching songs does not re-download or re-decode the same file.
 */
export function useWaveform(): void {
  const store = usePlayerStore()
  let token = 0

  async function load(url: string | undefined): Promise<void> {
    const current = (token += 1)
    if (!url) {
      store.setWaveform('idle', [])
      return
    }

    const cached = peakCache.get(url)
    if (cached) {
      store.setWaveform('ready', cached)
      return
    }

    store.setWaveform('loading', [])
    try {
      const peaks = await decodePeaks(url)
      peakCache.set(url, peaks)
      if (current === token) store.setWaveform('ready', peaks)
    } catch {
      if (current === token) store.setWaveform('error', [])
    }
  }

  watch(
    () => store.song?.audioUrl,
    (url) => {
      void load(url)
    },
    { immediate: true },
  )
}
