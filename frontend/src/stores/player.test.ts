import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import { usePlayerStore } from './player'

function fakeAudio(duration = 200): HTMLAudioElement {
  return {
    duration,
    currentTime: 0,
    volume: 1,
    muted: false,
  } as unknown as HTMLAudioElement
}

describe('player store seek', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('converts milliseconds to seconds instead of clamping to the duration value', () => {
    const store = usePlayerStore()
    const audio = fakeAudio()
    store.registerAudio(audio)

    store.seek(120_000)
    expect(audio.currentTime).toBe(120)

    store.seek(250_000)
    expect(audio.currentTime).toBe(200)

    store.seek(-10_000)
    expect(audio.currentTime).toBe(0)
  })
})
