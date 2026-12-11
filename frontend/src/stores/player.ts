import { computed, ref, shallowRef } from 'vue'
import { defineStore } from 'pinia'

import {
  deleteTrackLyrics,
  getTrack,
  refreshTrackLyrics,
  saveTrackLyrics,
  uploadTrackLyrics,
  withMediaToken,
  type ApiCardTrack,
  type ApiLyrics,
  type ApiTrack,
  type LyricsResponse,
} from '@/api/client'
import { clearSavedEdits } from '@/services/editsStorage'
import type { ResolvedLyrics, ResolvedSong } from '@/types/lyrics'
import type { QueueTrack, RepeatMode } from '@/types/player'
import type { EditorLine } from '@/utils/lyricsPatch'
import { lyricLineAt, parseTimedLyrics } from '@/utils/lrc'
import { clearPlayerState, loadPlayerState, savePlayerState } from '@/utils/playerStorage'

export type { QueueTrack, RepeatMode } from '@/types/player'

export type LoadStatus = 'idle' | 'loading' | 'ready' | 'missing' | 'error'

function toQueueTrack(track: ApiCardTrack): QueueTrack {
  return {
    id: track.id,
    title: track.title,
    artist: track.artist,
    album: track.album || undefined,
    posterUrl: withMediaToken(track.posterUrl),
    durationSeconds: track.durationSeconds,
  }
}

function toResolvedLyrics(lyrics: ApiLyrics): ResolvedLyrics {
  return {
    content: lyrics.content,
    format: lyrics.format,
    provider: lyrics.provider,
    providerLabel: lyrics.providerLabel,
    wordTimed: lyrics.wordTimed || lyrics.format === 'enhanced-lrc',
    source: lyrics.source,
  } as ResolvedLyrics
}

function toResolvedSong(track: ApiTrack): ResolvedSong {
  const lyrics = track.lyrics ? toResolvedLyrics(track.lyrics) : null
  return {
    id: track.id,
    title: track.title,
    artist: track.artist,
    artists: track.artists,
    album: track.album || undefined,
    durationSeconds: track.durationSeconds,
    audioUrl: withMediaToken(track.audioUrl) ?? '',
    posterUrl: withMediaToken(track.posterUrl),
    sourceType: track.sourceType,
    visibility: track.visibility,
    inLibrary: track.inLibrary,
    lyrics,
    lyricsError: lyrics ? null : 'No lyrics are stored for this track yet.',
    lyricsSource: track.lyricsSource ?? null,
    lyricsEtag: track.lyricsEtag ?? null,
    canEditLyrics: track.canEditLyrics ?? true,
    canShare: Boolean(track.canShare),
  }
}

export const usePlayerStore = defineStore('player', () => {
  const requestedSongId = ref('')
  const song = ref<ResolvedSong | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = ref<string | null>(null)
  const audioError = ref<string | null>(null)
  const lyricsEpoch = ref(0)
  const saving = ref(false)
  const saveError = ref<string | null>(null)

  const lyrics = computed(() => song.value?.lyrics ?? null)
  const isSynced = computed(
    () => song.value?.lyrics?.format === 'lrc' || song.value?.lyrics?.format === 'enhanced-lrc',
  )

  const currentTimeMs = ref(0)
  const durationMs = ref(0)
  const isPlaying = ref(false)
  const currentIndex = ref(-1)
  const volume = ref(1)
  const muted = ref(false)

  // The audio element lives in `GlobalPlayer.vue`; these refs let every page
  // drive the same transport and keep the queue across route changes.
  const audioElement = shallowRef<HTMLAudioElement | null>(null)
  const queue = ref<QueueTrack[]>([])
  const queueIndex = ref(-1)
  const shuffle = ref(false)
  const repeat = ref<RepeatMode>('off')
  const playIntent = ref(false)

  const timedLines = computed(() => parseTimedLyrics(lyrics.value?.content ?? ''))
  const currentLyricLine = computed(() =>
    timedLines.value.length > 0 ? lyricLineAt(timedLines.value, currentTimeMs.value) : '',
  )

  const editorOpen = ref(false)
  const editorLines = ref<EditorLine[]>([])
  const originalTimes = ref<number[]>([])
  const dirty = ref(false)

  let loadToken = 0
  let hydrated = false

  function persistPlayerState(): void {
    savePlayerState({
      queue: queue.value,
      currentId: song.value?.id ?? null,
      queueIndex: queueIndex.value,
      volume: volume.value,
      muted: muted.value,
      shuffle: shuffle.value,
      repeat: repeat.value,
    })
  }

  /** Restore the queue and volume after a page reload (audio starts paused). */
  async function hydrate(): Promise<void> {
    if (hydrated) return
    hydrated = true
    const saved = loadPlayerState()
    if (!saved) return

    volume.value = saved.volume
    muted.value = saved.muted
    shuffle.value = saved.shuffle
    repeat.value = saved.repeat
    queue.value = saved.queue
    queueIndex.value = saved.queueIndex
    const audio = audioElement.value
    if (audio) {
      audio.volume = saved.volume
      audio.muted = saved.muted
    }

    const current = saved.queue.find((entry) => entry.id === saved.currentId)
    // A direct /player/:id visit loads that track immediately. Keep the saved
    // queue and volume, but never let hydration replace the URL's track.
    if (song.value || requestedSongId.value) {
      if (queue.value.length === 0) {
        queue.value = saved.queue
        queueIndex.value = saved.queueIndex
      }
      return
    }
    if (!current) return
    await load(current.id)
    if (status.value !== 'ready') {
      queue.value = []
      queueIndex.value = -1
      clearPlayerState()
    }
  }

  function resetTransient(): void {
    editorOpen.value = false
    editorLines.value = []
    originalTimes.value = []
    dirty.value = false
    currentIndex.value = -1
    currentTimeMs.value = 0
    durationMs.value = 0
    isPlaying.value = false
    saveError.value = null
  }

  async function load(songId: string): Promise<void> {
    const token = (loadToken += 1)
    requestedSongId.value = songId
    lyricsEpoch.value += 1
    status.value = 'loading'
    error.value = null
    audioError.value = null
    song.value = null
    resetTransient()

    try {
      const track = await getTrack(songId)
      if (token !== loadToken) return

      song.value = toResolvedSong(track)
      durationMs.value = track.durationSeconds * 1000
      status.value = 'ready'
      if (!song.value.lyrics) error.value = song.value.lyricsError
      persistPlayerState()
    } catch (cause) {
      if (token !== loadToken) return
      const message = cause instanceof Error ? cause.message : String(cause)
      const statusCode = (cause as { status?: number }).status
      status.value = statusCode === 404 ? 'missing' : 'error'
      error.value = message
      playIntent.value = false
      audioElement.value?.pause()
    }
  }

  function applyLyricsResponse(response: LyricsResponse): void {
    const current = song.value
    if (!current) return
    const lyrics = response.lyrics ? toResolvedLyrics(response.lyrics) : null
    current.lyrics = lyrics
    current.lyricsSource = response.source
    current.lyricsEtag = response.etag
    current.lyricsError = lyrics ? null : current.lyricsError
    error.value = lyrics ? null : error.value
    lyricsEpoch.value += 1
  }

  async function saveLyrics(content: string): Promise<void> {
    const current = song.value
    if (!current) return
    saving.value = true
    saveError.value = null
    try {
      const response = await saveTrackLyrics(current.id, content, current.lyricsEtag)
      applyLyricsResponse(response)
      clearSavedEdits(current.id)
    } catch (cause) {
      saveError.value = cause instanceof Error ? cause.message : String(cause)
      throw cause
    } finally {
      saving.value = false
    }
  }

  async function uploadLyricsFile(file: File): Promise<void> {
    const current = song.value
    if (!current) return
    saving.value = true
    saveError.value = null
    try {
      const response = await uploadTrackLyrics(current.id, file)
      applyLyricsResponse(response)
      clearSavedEdits(current.id)
    } catch (cause) {
      saveError.value = cause instanceof Error ? cause.message : String(cause)
      throw cause
    } finally {
      saving.value = false
    }
  }

  async function deleteMyLyrics(): Promise<void> {
    const current = song.value
    if (!current) return
    saving.value = true
    saveError.value = null
    try {
      const response = await deleteTrackLyrics(current.id)
      applyLyricsResponse(response)
      clearSavedEdits(current.id)
    } catch (cause) {
      saveError.value = cause instanceof Error ? cause.message : String(cause)
      throw cause
    } finally {
      saving.value = false
    }
  }

  async function refreshLyrics(): Promise<void> {
    const current = song.value
    if (!current) return
    try {
      const result = await refreshTrackLyrics(current.id)
      await load(current.id)
      if (result.status === 'queued') {
        // The worker may still be talking to LRCLIB; refresh quietly twice.
        window.setTimeout(() => void load(current.id), 2500)
        window.setTimeout(() => void load(current.id), 7000)
      }
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : String(cause)
    }
  }

  function setPlayback(payload: {
    currentTimeMs?: number
    durationMs?: number
    isPlaying?: boolean
    currentIndex?: number
    volume?: number
    muted?: boolean
  }): void {
    if (payload.currentTimeMs !== undefined) currentTimeMs.value = payload.currentTimeMs
    if (payload.durationMs !== undefined && payload.durationMs > 0)
      durationMs.value = payload.durationMs
    if (payload.isPlaying !== undefined) isPlaying.value = payload.isPlaying
    if (payload.currentIndex !== undefined) currentIndex.value = payload.currentIndex
    if (payload.volume !== undefined) volume.value = payload.volume
    if (payload.muted !== undefined) muted.value = payload.muted
  }

  function setEditorLines(lines: EditorLine[]): void {
    editorLines.value = lines
  }

  function setOriginalTimes(times: number[]): void {
    originalTimes.value = [...times]
  }

  function setDirty(value: boolean): void {
    dirty.value = value
  }

  function toggleEditor(): void {
    if (!isSynced.value) return
    editorOpen.value = !editorOpen.value
  }

  function setAudioError(message: string | null): void {
    audioError.value = message
  }

  function setError(message: string | null): void {
    error.value = message
  }

  // --- Shared transport ---------------------------------------------------

  function registerAudio(element: HTMLAudioElement | null): void {
    audioElement.value = element
    if (!element) return
    element.volume = volume.value
    element.muted = muted.value
  }

  function syncQueueIndex(songId: string): void {
    const index = queue.value.findIndex((entry) => entry.id === songId)
    if (index >= 0) queueIndex.value = index
  }

  function setQueue(tracks: ApiCardTrack[], startId?: string): void {
    if (tracks.length === 0) return
    const seen = new Set<string>()
    queue.value = tracks.map(toQueueTrack).filter((track) => {
      if (seen.has(track.id)) return false
      seen.add(track.id)
      return true
    })
    queueIndex.value = startId ? queue.value.findIndex((entry) => entry.id === startId) : -1
    persistPlayerState()
  }

  async function playTrack(songId: string, tracks?: ApiCardTrack[]): Promise<void> {
    if (tracks && tracks.length > 0) setQueue(tracks, songId)
    else syncQueueIndex(songId)
    persistPlayerState()

    playIntent.value = true
    const audio = audioElement.value

    if (song.value?.id === songId) {
      if (!audio) return
      if (audio.ended || audio.currentTime >= audio.duration - 0.15) audio.currentTime = 0
      try {
        await audio.play()
      } catch (cause) {
        setAudioError(cause instanceof Error ? cause.message : String(cause))
        playIntent.value = false
      }
      return
    }

    await load(songId)
  }

  async function playFromQueue(index: number): Promise<void> {
    const entry = queue.value[index]
    if (!entry) return
    queueIndex.value = index
    await playTrack(entry.id)
  }

  async function togglePlayback(): Promise<void> {
    const audio = audioElement.value
    if (!audio) return

    if (audio.paused) {
      playIntent.value = true
      try {
        await audio.play()
      } catch (cause) {
        setAudioError(cause instanceof Error ? cause.message : String(cause))
        playIntent.value = false
      }
      return
    }

    playIntent.value = false
    audio.pause()
  }

  function seek(ms: number): void {
    const audio = audioElement.value
    if (!audio) return
    // `audio.duration` is in seconds while every caller passes milliseconds.
    // Convert it before clamping or long seeks collapse to the first fraction
    // of a second.
    const limitMs =
      Number.isFinite(audio.duration) && audio.duration > 0
        ? audio.duration * 1000
        : durationMs.value
    audio.currentTime = Math.min(Math.max(ms, 0), Math.max(0, limitMs)) / 1000
  }

  function setVolume(value: number): void {
    const next = Math.min(1, Math.max(0, value))
    volume.value = next
    muted.value = next === 0
    const audio = audioElement.value
    if (audio) {
      audio.volume = next
      audio.muted = next === 0
    }
    persistPlayerState()
  }

  function toggleMute(): void {
    const audio = audioElement.value
    if (!audio) return
    const next = !audio.muted
    audio.muted = next
    if (!next && audio.volume === 0) {
      audio.volume = 0.6
      volume.value = 0.6
    }
    muted.value = next
    persistPlayerState()
  }

  function stopPlayback(): void {
    const audio = audioElement.value
    playIntent.value = false
    if (audio) {
      audio.pause()
      audio.currentTime = 0
    }
    setPlayback({ currentTimeMs: 0, isPlaying: false })
  }

  /** Drops the session's queue and stops the shared audio element. */
  function reset(): void {
    loadToken += 1
    playIntent.value = false
    const audio = audioElement.value
    if (audio) {
      audio.pause()
      audio.removeAttribute('src')
      audio.load()
    }
    song.value = null
    requestedSongId.value = ''
    status.value = 'idle'
    error.value = null
    audioError.value = null
    queue.value = []
    queueIndex.value = -1
    clearPlayerState()
    resetTransient()
  }

  async function nextTrack(auto = false): Promise<void> {
    if (queue.value.length === 0) {
      if (auto) stopPlayback()
      return
    }

    if (repeat.value === 'one' && auto) {
      seek(0)
      playIntent.value = true
      try {
        await audioElement.value?.play()
      } catch {
        // The error listener on the audio element reports the failure.
      }
      return
    }

    let index = queueIndex.value
    if (index < 0 && song.value) {
      index = queue.value.findIndex((entry) => entry.id === song.value?.id)
    }

    if (shuffle.value && queue.value.length > 1) {
      do {
        index = Math.floor(Math.random() * queue.value.length)
      } while (index === queueIndex.value)
    } else {
      index += 1
      if (index >= queue.value.length) {
        if (auto && repeat.value !== 'all') {
          stopPlayback()
          return
        }
        index = 0
      }
    }

    queueIndex.value = index
    playIntent.value = true
    const next = queue.value[index]
    if (next) await load(next.id)
  }

  async function previousTrack(): Promise<void> {
    if (currentTimeMs.value > 3000) {
      seek(0)
      return
    }
    if (queue.value.length === 0) return

    let index = queueIndex.value
    if (index < 0 && song.value) {
      index = queue.value.findIndex((entry) => entry.id === song.value?.id)
    }
    index = index <= 0 ? queue.value.length - 1 : index - 1

    queueIndex.value = index
    playIntent.value = true
    const previous = queue.value[index]
    if (previous) await load(previous.id)
  }

  function handleEnded(): void {
    if (repeat.value === 'one') {
      seek(0)
      playIntent.value = true
      void audioElement.value?.play().catch(() => undefined)
      return
    }
    void nextTrack(true)
  }

  function toggleShuffle(): void {
    shuffle.value = !shuffle.value
    persistPlayerState()
  }

  function cycleRepeat(): RepeatMode {
    repeat.value = repeat.value === 'off' ? 'all' : repeat.value === 'all' ? 'one' : 'off'
    persistPlayerState()
    return repeat.value
  }

  return {
    requestedSongId,
    song,
    status,
    error,
    audioError,
    lyricsEpoch,
    lyrics,
    isSynced,
    saving,
    saveError,
    currentTimeMs,
    durationMs,
    isPlaying,
    currentIndex,
    volume,
    muted,
    audioElement,
    queue,
    queueIndex,
    shuffle,
    repeat,
    playIntent,
    currentLyricLine,
    editorOpen,
    editorLines,
    originalTimes,
    dirty,
    load,
    refreshLyrics,
    saveLyrics,
    uploadLyricsFile,
    deleteMyLyrics,
    setPlayback,
    setEditorLines,
    setOriginalTimes,
    setDirty,
    toggleEditor,
    setAudioError,
    setError,
    registerAudio,
    setQueue,
    playTrack,
    playFromQueue,
    hydrate,
    togglePlayback,
    seek,
    setVolume,
    toggleMute,
    stopPlayback,
    reset,
    nextTrack,
    previousTrack,
    handleEnded,
    toggleShuffle,
    cycleRepeat,
  }
})
