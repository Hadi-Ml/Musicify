import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { clearSongLyricsCache, loadSong } from '@/api/mockApi'
import { clearSavedEdits } from '@/services/editsStorage'
import type { ResolvedSong } from '@/types/lyrics'
import type { EditorLine } from '@/utils/lyricsPatch'

export type LoadStatus = 'idle' | 'loading' | 'ready' | 'missing' | 'error'
export type WaveformStatus = 'idle' | 'loading' | 'ready' | 'error'

export const usePlayerStore = defineStore('player', () => {
  const requestedSongId = ref('')
  const song = ref<ResolvedSong | null>(null)
  const status = ref<LoadStatus>('idle')
  const error = ref<string | null>(null)
  const audioError = ref<string | null>(null)
  const lyricsEpoch = ref(0)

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

  const waveformPeaks = ref<number[]>([])
  const waveformStatus = ref<WaveformStatus>('idle')
  const themeEpoch = ref(0)

  const editorOpen = ref(false)
  const editorLines = ref<EditorLine[]>([])
  const originalTimes = ref<number[]>([])
  const dirty = ref(false)

  let loadToken = 0

  async function load(songId: string, options: { force?: boolean } = {}): Promise<void> {
    const token = (loadToken += 1)
    requestedSongId.value = songId
    lyricsEpoch.value += 1
    status.value = 'loading'
    error.value = null
    audioError.value = null
    song.value = null
    editorOpen.value = false
    editorLines.value = []
    originalTimes.value = []
    dirty.value = false
    currentIndex.value = -1
    currentTimeMs.value = 0
    durationMs.value = 0
    isPlaying.value = false
    waveformPeaks.value = []
    waveformStatus.value = 'idle'

    if (options.force) {
      clearSongLyricsCache(songId)
      clearSavedEdits(songId)
    }

    try {
      const result = await loadSong(songId)
      if (token !== loadToken) return

      if (!result) {
        status.value = 'missing'
        return
      }

      song.value = result
      durationMs.value = result.durationSeconds * 1000
      status.value = 'ready'
      if (!result.lyrics) error.value = result.lyricsError
    } catch (cause) {
      if (token !== loadToken) return
      status.value = 'error'
      error.value = cause instanceof Error ? cause.message : String(cause)
    }
  }

  function refreshLyrics(): Promise<void> {
    if (!requestedSongId.value) return Promise.resolve()
    return load(requestedSongId.value, { force: true })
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

  function setWaveform(status: WaveformStatus, peaks: number[] = []): void {
    waveformStatus.value = status
    waveformPeaks.value = peaks
  }

  function bumpTheme(): void {
    themeEpoch.value += 1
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

  return {
    requestedSongId,
    song,
    status,
    error,
    audioError,
    lyricsEpoch,
    lyrics,
    isSynced,
    currentTimeMs,
    durationMs,
    isPlaying,
    currentIndex,
    volume,
    muted,
    waveformPeaks,
    waveformStatus,
    themeEpoch,
    editorOpen,
    editorLines,
    originalTimes,
    dirty,
    load,
    refreshLyrics,
    setPlayback,
    setWaveform,
    bumpTheme,
    setEditorLines,
    setOriginalTimes,
    setDirty,
    toggleEditor,
    setAudioError,
    setError,
  }
})
