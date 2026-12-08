import { onBeforeUnmount, watch, type Ref } from 'vue'
import Lyrica from 'lyrica'

import { usePlayerStore } from '@/stores/player'
import { clearSavedEdits, readSavedEdits, writeSavedEdits } from '@/services/editsStorage'
import type { LyricFormat, ResolvedLyrics } from '@/types/lyrics'
import {
  applyTimesInPlace,
  buildEditorLines,
  patchLineStart,
  updateDomLineTimes,
  type EditorLine,
} from '@/utils/lyricsPatch'
import { roundToCentisecond } from '@/utils/time'

interface LyricEngineOptions {
  audioEl: Ref<HTMLAudioElement | null>
  lyricsEl: Ref<HTMLElement | null>
}

/**
 * Owns the single Lyrica instance for the page.
 *
 * Lyrica has no `destroy()` and no timestamp setter, so the engine:
 *  - keeps one instance alive for a given (audio, container, lyrics) triple;
 *  - patches the live `getData().times` array in place, which its 10 ms sync
 *    loop reads directly — edits apply immediately without re-instantiating;
 *  - lets Vue replace the audio/container nodes on song or epoch changes so an
 *    old instance's anonymous listeners stay attached to detached nodes.
 */
export function useLyricEngine({ audioEl, lyricsEl }: LyricEngineOptions) {
  const store = usePlayerStore()

  let instance: Lyrica | null = null
  let attachedAudio: HTMLAudioElement | null = null
  let attachedContainer: HTMLElement | null = null
  let attachedLyrics: ResolvedLyrics | null = null
  let originalTimes: number[] = []
  let originalStarts: number[] = []
  let format: Extract<LyricFormat, 'lrc' | 'enhanced-lrc'> = 'lrc'
  let cleanupAudio: (() => void) | null = null

  function trackDurationMs(): number {
    const fromAudio = attachedAudio?.duration ?? audioEl.value?.duration
    if (fromAudio && Number.isFinite(fromAudio) && fromAudio > 0) return fromAudio * 1000
    if (store.durationMs > 0) return store.durationMs
    return (store.song?.durationSeconds ?? 0) * 1000
  }

  function refreshIndex(): void {
    if (!instance) {
      store.setPlayback({ currentIndex: -1 })
      return
    }
    const current = instance.getCurrent()
    store.setPlayback({ currentIndex: current?.[2] ?? -1 })
  }

  function rebuildEditorLines(data: ReturnType<Lyrica['getData']>): void {
    const lines: EditorLine[] = buildEditorLines(data, trackDurationMs()).map((line, index) => ({
      ...line,
      originalStartMs: originalStarts[index] ?? line.startMs,
    }))
    store.setEditorLines(lines)
    store.setDirty(data.times.some((time, index) => time !== originalTimes[index]))
  }

  function teardown(): void {
    if (instance) {
      instance.pause()
      instance = null
    }
    // Do not empty the container here: Vue removes or replaces the stage node
    // on song/epoch changes, and Lyrica's audio `seeked` handler can still fire
    // on the detached audio element. Clearing the DOM first makes that handler
    // throw while querying its `.lyric` children.
    attachedAudio = null
    attachedContainer = null
    attachedLyrics = null
    originalTimes = []
    originalStarts = []
    store.setEditorLines([])
    store.setOriginalTimes([])
    store.setDirty(false)
    store.setPlayback({ currentIndex: -1 })
  }

  function init(): void {
    const audio = audioEl.value
    const container = lyricsEl.value
    const lyrics = store.lyrics

    if (!audio || !container || !lyrics || !store.isSynced) {
      teardown()
      return
    }

    if (
      instance &&
      audio === attachedAudio &&
      container === attachedContainer &&
      lyrics === attachedLyrics
    ) {
      return
    }

    teardown()
    attachedAudio = audio
    attachedContainer = container
    attachedLyrics = lyrics
    format = lyrics.format === 'enhanced-lrc' ? 'enhanced-lrc' : 'lrc'

    const advanced = format === 'enhanced-lrc'
    instance = new Lyrica(lyrics.content, {
      type: 'sync',
      audioElement: audio,
      containerElement: container,
      isAdvanced: advanced,
      doAdvanced: advanced,
      animations: {
        type: 'scroll',
        autoScroll: true,
        wheelScroll: true,
        touchScroll: true,
        changeOnclick: true,
        activeLineAlignment: 'center',
      },
    })

    const data = instance.getData()
    if (data.lines.length === 0) {
      teardown()
      store.setError(
        'Lyrics were found but could not be parsed. The file may use an unsupported timestamp format.',
      )
      return
    }

    // Lyrica 1.0.9 workaround: in advanced scroll mode, seeking while no line
    // is `.active` and the seek lands on the first line makes the library skip
    // line activation (it compares `Number(null)` with index 0) and then throw
    // on a missing `.active p`. One synchronous tick creates the first active
    // line; the interval is cleared immediately afterwards.
    if (advanced) {
      instance.start()
      instance.pause()
    }

    originalTimes = [...data.times]
    store.setOriginalTimes(originalTimes)
    originalStarts = buildEditorLines(data, trackDurationMs()).map((line) => line.startMs)

    const saved = readSavedEdits(store.requestedSongId)
    if (saved && saved.format === format && applyTimesInPlace(data, saved.times)) {
      updateDomLineTimes(container, data)
    }

    rebuildEditorLines(data)

    if (!audio.paused) instance.start()
    refreshIndex()
  }

  function attachAudio(audio: HTMLAudioElement): () => void {
    const onTimeUpdate = () => {
      store.setPlayback({
        currentTimeMs: audio.currentTime * 1000,
        durationMs: Number.isFinite(audio.duration) ? audio.duration * 1000 : undefined,
        isPlaying: !audio.paused,
      })
      refreshIndex()
    }
    const onLoadedMetadata = () => {
      if (Number.isFinite(audio.duration)) {
        store.setPlayback({ durationMs: audio.duration * 1000 })
      }
      refreshIndex()
    }
    const onPlay = () => {
      store.setPlayback({ isPlaying: true })
      refreshIndex()
    }
    const onPause = () => {
      store.setPlayback({ isPlaying: false })
      refreshIndex()
    }
    const onSeeked = () => refreshIndex()
    const onError = () => {
      const code = audio.error?.code
      store.setAudioError(
        code
          ? `Audio could not be loaded (media error ${code}). Check that samples/ is mounted and the file exists.`
          : 'Audio could not be loaded.',
      )
    }

    audio.addEventListener('timeupdate', onTimeUpdate)
    audio.addEventListener('loadedmetadata', onLoadedMetadata)
    audio.addEventListener('play', onPlay)
    audio.addEventListener('pause', onPause)
    audio.addEventListener('seeked', onSeeked)
    audio.addEventListener('error', onError)

    return () => {
      audio.removeEventListener('timeupdate', onTimeUpdate)
      audio.removeEventListener('loadedmetadata', onLoadedMetadata)
      audio.removeEventListener('play', onPlay)
      audio.removeEventListener('pause', onPause)
      audio.removeEventListener('seeked', onSeeked)
      audio.removeEventListener('error', onError)
    }
  }

  watch(audioEl, (audio, previous) => {
    if (audio === previous) return
    cleanupAudio?.()
    cleanupAudio = audio ? attachAudio(audio) : null
  })

  watch([() => store.lyrics, audioEl, lyricsEl], init, { flush: 'post' })

  function setLineTime(index: number, desiredMs: number): void {
    if (!instance || !attachedContainer) return
    const data = instance.getData()
    const result = patchLineStart(data, index, desiredMs, trackDurationMs())
    if (!result.changed) return

    updateDomLineTimes(attachedContainer, data)
    rebuildEditorLines(data)
    writeSavedEdits(store.requestedSongId, format, data.times)
    refreshIndex()
  }

  function nudgeLine(index: number, deltaMs: number): void {
    const line = store.editorLines[index]
    if (!line) return
    setLineTime(index, roundToCentisecond(line.startMs + deltaMs))
  }

  function resetLineTimes(): void {
    if (!instance || !attachedContainer || originalTimes.length === 0) return
    const data = instance.getData()
    if (!applyTimesInPlace(data, originalTimes)) return

    updateDomLineTimes(attachedContainer, data)
    rebuildEditorLines(data)
    clearSavedEdits(store.requestedSongId)
    store.setDirty(false)
    refreshIndex()
  }

  function seekToLine(index: number): void {
    instance?.goTo({ index })
  }

  onBeforeUnmount(() => {
    teardown()
    cleanupAudio?.()
    cleanupAudio = null
  })

  return {
    setLineTime,
    nudgeLine,
    resetLineTimes,
    seekToLine,
  }
}
