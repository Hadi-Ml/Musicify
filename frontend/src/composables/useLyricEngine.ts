import { onBeforeUnmount, watch, type Ref } from 'vue'
import Lyrica from 'lyrica'

import { usePlayerStore } from '@/stores/player'
import { clearSavedEdits, readSavedEdits, writeSavedEdits } from '@/services/editsStorage'
import type { LyricFormat, ResolvedLyrics } from '@/types/lyrics'
import {
  applySnapshotInPlace,
  applyTimesInPlace,
  buildEditorLines,
  cloneSnapshot,
  insertLine,
  paintActiveLine,
  patchLineStart,
  removeLine,
  renderLyricsDom,
  serializeLrc,
  snapshotLineStarts,
  updateDomLineTimes,
  updateLineText,
  type EditorLine,
  type InsertLineResult,
  type LyricsSnapshot,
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
 *  - rebuilds the rendered lyric nodes after structural text/line edits while
 *    keeping the same container, so Lyrica's click/scroll listeners survive.
 */
export function useLyricEngine({ audioEl, lyricsEl }: LyricEngineOptions) {
  const store = usePlayerStore()

  let instance: Lyrica | null = null
  let attachedAudio: HTMLAudioElement | null = null
  let attachedContainer: HTMLElement | null = null
  let attachedLyrics: ResolvedLyrics | null = null
  let originalSnapshot: LyricsSnapshot | null = null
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

  function forceResync(): void {
    // A synthetic `seeked` makes Lyrica run findIndex() again without moving
    // the playhead. That re-aligns its internal line cursor after a line is
    // inserted or removed.
    attachedAudio?.dispatchEvent(new Event('seeked'))
    refreshIndex()
  }

  function matchesOriginal(data: ReturnType<Lyrica['getData']>): boolean {
    const snapshot = originalSnapshot
    if (!snapshot) return true
    if (data.times.length !== snapshot.times.length) return false
    if (data.lines.length !== snapshot.lines.length) return false

    for (let index = 0; index < data.times.length; index += 1) {
      if (data.times[index] !== snapshot.times[index]) return false
    }

    for (let index = 0; index < data.lines.length; index += 1) {
      const current = data.lines[index]
      const original = snapshot.lines[index]
      if (Array.isArray(current) || Array.isArray(original)) {
        if (!Array.isArray(current) || !Array.isArray(original)) return false
        if (current.length !== original.length) return false
        for (let word = 0; word < current.length; word += 1) {
          if (current[word] !== original[word]) return false
        }
      } else if (current !== original) {
        return false
      }
    }
    return true
  }

  function rebuildEditorLines(data: ReturnType<Lyrica['getData']>): void {
    const originalStarts =
      originalSnapshot && data.lines.length === originalSnapshot.lines.length
        ? snapshotLineStarts(originalSnapshot)
        : []

    const lines: EditorLine[] = buildEditorLines(data, trackDurationMs()).map((line, index) => ({
      ...line,
      originalStartMs: originalStarts[index] ?? line.startMs,
    }))
    store.setEditorLines(lines)
    store.setDirty(!matchesOriginal(data))
  }

  function persist(data: ReturnType<Lyrica['getData']>): void {
    writeSavedEdits(store.requestedSongId, format, {
      lines: data.lines,
      linesCounts: data.linesCounts,
      times: data.times,
    })
  }

  function rerenderLyrics(data: ReturnType<Lyrica['getData']>): void {
    if (!attachedContainer) return
    renderLyricsDom(attachedContainer, data)
    paintActiveLine(attachedContainer, store.currentIndex)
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
    originalSnapshot = null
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

    originalSnapshot = cloneSnapshot(data)
    store.setOriginalTimes([...data.times])

    const saved = readSavedEdits(store.requestedSongId)
    let restored = false
    if (saved && saved.format === format) {
      if (saved.version === 2) {
        const snapshot: LyricsSnapshot = {
          lines: saved.lines,
          linesCounts: saved.linesCounts,
          times: saved.times,
        }
        if (applySnapshotInPlace(data, snapshot)) {
          renderLyricsDom(container, data)
          restored = true
        }
      } else if (applyTimesInPlace(data, saved.times)) {
        updateDomLineTimes(container, data)
        restored = true
      }
    }

    if (restored) paintActiveLine(container, store.currentIndex)
    rebuildEditorLines(data)

    if (!audio.paused) instance.start()
    refreshIndex()
  }

  function attachAudio(audio: HTMLAudioElement): () => void {
    // A newly created element starts at full volume; carry the transport state
    // across song/lyric refreshes so the slider matches what is audible.
    audio.volume = store.volume
    audio.muted = store.muted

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
    const onVolumeChange = () => {
      store.setPlayback({ volume: audio.volume, muted: audio.muted })
    }
    const onError = () => {
      const code = audio.error?.code
      store.setAudioError(
        code
          ? `Audio could not be loaded (media error ${code}). The stored file may be missing.`
          : 'Audio could not be loaded.',
      )
    }

    audio.addEventListener('timeupdate', onTimeUpdate)
    audio.addEventListener('loadedmetadata', onLoadedMetadata)
    audio.addEventListener('play', onPlay)
    audio.addEventListener('pause', onPause)
    audio.addEventListener('seeked', onSeeked)
    audio.addEventListener('volumechange', onVolumeChange)
    audio.addEventListener('error', onError)

    return () => {
      audio.removeEventListener('timeupdate', onTimeUpdate)
      audio.removeEventListener('loadedmetadata', onLoadedMetadata)
      audio.removeEventListener('play', onPlay)
      audio.removeEventListener('pause', onPause)
      audio.removeEventListener('seeked', onSeeked)
      audio.removeEventListener('volumechange', onVolumeChange)
      audio.removeEventListener('error', onError)
    }
  }

  watch(
    audioEl,
    (audio, previous) => {
      if (audio === previous) return
      cleanupAudio?.()
      cleanupAudio = audio ? attachAudio(audio) : null
    },
    // The shared player registers its audio element before this view mounts.
    // Without `immediate`, no listeners attach and the editor never learns the
    // current lyric line.
    { immediate: true },
  )

  watch([() => store.lyrics, audioEl, lyricsEl], init, { flush: 'post' })

  function setLineTime(index: number, desiredMs: number): void {
    if (!instance || !attachedContainer) return
    const data = instance.getData()
    const result = patchLineStart(data, index, desiredMs, trackDurationMs())
    if (!result.changed) return

    updateDomLineTimes(attachedContainer, data)
    rebuildEditorLines(data)
    persist(data)
    refreshIndex()
  }

  function nudgeLine(index: number, deltaMs: number): void {
    const line = store.editorLines[index]
    if (!line) return
    setLineTime(index, roundToCentisecond(line.startMs + deltaMs))
  }

  function setLineText(index: number, text: string): void {
    if (!instance || !attachedContainer) return
    const data = instance.getData()
    if (!updateLineText(data, index, text)) return

    rerenderLyrics(data)
    rebuildEditorLines(data)
    persist(data)
    refreshIndex()
  }

  function addLine(afterIndex: number, desiredMs: number): InsertLineResult | null {
    if (!instance || !attachedContainer) return null
    const data = instance.getData()
    const result = insertLine(data, afterIndex, 'New line', desiredMs, trackDurationMs())
    if (!result) return null

    rerenderLyrics(data)
    rebuildEditorLines(data)
    persist(data)
    forceResync()
    return result
  }

  function removeLineAt(index: number): void {
    if (!instance || !attachedContainer) return
    const data = instance.getData()
    if (!removeLine(data, index)) return

    rerenderLyrics(data)
    rebuildEditorLines(data)
    persist(data)
    forceResync()
  }

  function resetLyrics(): void {
    if (!instance || !attachedContainer || !originalSnapshot) return
    const data = instance.getData()
    if (!applySnapshotInPlace(data, originalSnapshot)) return

    rerenderLyrics(data)
    rebuildEditorLines(data)
    clearSavedEdits(store.requestedSongId)
    forceResync()
  }

  function seekToLine(index: number): void {
    instance?.goTo({ index })
  }

  /** Serialise the current live structure for server persistence. */
  function serializeCurrent(): string | null {
    if (!instance) return null
    return serializeLrc(instance.getData())
  }

  /** Make the current structure the new baseline after a successful save. */
  function markSaved(): void {
    if (!instance) return
    const data = instance.getData()
    originalSnapshot = cloneSnapshot(data)
    store.setOriginalTimes([...data.times])
    store.setDirty(false)
  }

  onBeforeUnmount(() => {
    teardown()
    cleanupAudio?.()
    cleanupAudio = null
  })

  return {
    setLineTime,
    nudgeLine,
    setLineText,
    addLine,
    removeLineAt,
    resetLyrics,
    seekToLine,
    serializeCurrent,
    markSaved,
  }
}
