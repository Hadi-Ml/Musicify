import { onBeforeUnmount, onMounted, watch } from 'vue'
import { storeToRefs } from 'pinia'

import type { usePlayerStore } from '@/stores/player'

type PlayerStore = ReturnType<typeof usePlayerStore>

const BASE_TITLE = 'Musicify · Lyric Player'

function mediaSession(): MediaSession | null {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) return null
  return navigator.mediaSession
}

/**
 * Publish the currently playing track to the OS media controls.
 *
 * Browsers use this metadata for the lock screen / system media widget, and
 * route the widget's play, pause and skip buttons back through these handlers.
 * Everything stays inside the web app: no native plugin or OS API is touched.
 */
export function useMediaSession(store: PlayerStore): void {
  const { song, isPlaying, currentTimeMs, durationMs } = storeToRefs(store)

  let lastPositionUpdate = 0

  function syncMetadata(): void {
    const track = song.value
    document.title = track ? `${track.title} — ${track.artist} · Musicify` : BASE_TITLE

    const session = mediaSession()
    if (!session) return
    if (!track) {
      session.metadata = null
      session.playbackState = 'none'
      return
    }
    if (typeof MediaMetadata === 'undefined') {
      session.metadata = null
      return
    }

    const artwork = track.posterUrl
      ? [{ src: track.posterUrl, sizes: '512x512', type: 'image/jpeg' }]
      : []
    session.metadata = new MediaMetadata({
      title: track.title,
      artist: track.artist,
      album: track.album || 'Musicify',
      artwork,
    })
  }

  function syncPlaybackState(): void {
    const session = mediaSession()
    if (!session) return
    if (!song.value) {
      session.playbackState = 'none'
      return
    }
    session.playbackState = isPlaying.value ? 'playing' : 'paused'
  }

  function syncPosition(force = false): void {
    const session = mediaSession()
    if (!session || !song.value) return
    const duration = durationMs.value / 1000
    if (!Number.isFinite(duration) || duration <= 0) return

    // `timeupdate` fires several times per second; the OS only needs an
    // occasional position update while playing.
    const now = Date.now()
    if (!force && isPlaying.value && now - lastPositionUpdate < 900) return
    lastPositionUpdate = now

    try {
      session.setPositionState({
        duration,
        playbackRate: Math.max(0.25, store.audioElement?.playbackRate || 1),
        position: Math.min(Math.max(0, currentTimeMs.value / 1000), duration),
      })
    } catch {
      // Some browsers expose the session but not position state.
    }
  }

  function handle(action: MediaSessionAction, handler: MediaSessionActionHandler | null): void {
    const session = mediaSession()
    if (!session) return
    try {
      session.setActionHandler(action, handler)
    } catch {
      // Unsupported action in this browser; the other handlers still work.
    }
  }

  function pause(): void {
    const audio = store.audioElement
    if (!audio || audio.paused) return
    audio.pause()
  }

  function play(): void {
    const audio = store.audioElement
    if (!audio || !audio.paused) return
    void store.togglePlayback()
  }

  function seekBy(deltaMs: number): void {
    store.seek(Math.max(0, store.currentTimeMs + deltaMs))
    syncPosition(true)
  }

  function registerHandlers(): void {
    handle('play', () => play())
    handle('pause', () => pause())
    handle('stop', () => store.stopPlayback())
    handle('previoustrack', () => void store.previousTrack())
    handle('nexttrack', () => void store.nextTrack())
    handle('seekbackward', (details) => seekBy(-(details.seekOffset ?? 10_000)))
    handle('seekforward', (details) => seekBy(details.seekOffset ?? 10_000))
    handle('seekto', (details) => {
      if (typeof details.seekTime !== 'number') return
      store.seek(details.seekTime * 1000)
      syncPosition(true)
    })
  }

  function clearHandlers(): void {
    for (const action of [
      'play',
      'pause',
      'stop',
      'previoustrack',
      'nexttrack',
      'seekbackward',
      'seekforward',
      'seekto',
    ] as MediaSessionAction[]) {
      handle(action, null)
    }
  }

  onMounted(() => {
    registerHandlers()
    syncMetadata()
    syncPlaybackState()
  })

  watch(
    () => song.value?.id,
    () => {
      lastPositionUpdate = 0
      syncMetadata()
      syncPlaybackState()
      syncPosition(true)
    },
  )

  watch(isPlaying, () => {
    syncPlaybackState()
    syncPosition(true)
  })

  watch([currentTimeMs, durationMs], () => syncPosition(), { flush: 'post' })

  onBeforeUnmount(() => {
    clearHandlers()
    const session = mediaSession()
    if (session) {
      session.metadata = null
      session.playbackState = 'none'
    }
    document.title = BASE_TITLE
  })
}
