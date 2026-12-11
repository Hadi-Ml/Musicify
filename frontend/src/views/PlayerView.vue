<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import MediaPlayer from '@/components/MediaPlayer.vue'
import PosterArt from '@/components/PosterArt.vue'
import DownloadMenu from '@/components/DownloadMenu.vue'
import ShareDialog from '@/components/ShareDialog.vue'
import SidePanel from '@/components/SidePanel.vue'
import TimingEditor from '@/components/TimingEditor.vue'
import { useLyricEngine } from '@/composables/useLyricEngine'
import { useAuthStore } from '@/stores/auth'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore } from '@/stores/player'
import { formatClock } from '@/utils/time'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const store = usePlayerStore()
const library = useLibraryStore()
const {
  song,
  status,
  error,
  audioError,
  lyrics,
  isSynced,
  lyricsEpoch,
  currentTimeMs,
  durationMs,
  currentIndex,
  isPlaying,
  volume,
  muted,
  editorOpen,
  editorLines,
  dirty,
  requestedSongId,
  saving,
  saveError,
  audioElement,
  queue,
  queueIndex,
  shuffle,
  repeat,
} = storeToRefs(store)

const lyricsEl = ref<HTMLElement | null>(null)
const lyricFile = ref<HTMLInputElement | null>(null)
const playlistOpen = ref(false)
const shareOpen = ref(false)
const savingLibrary = ref(false)
const libraryError = ref<string | null>(null)

const engine = useLyricEngine({ audioEl: audioElement, lyricsEl })

const isSaved = computed(() => Boolean(song.value?.inLibrary))

async function toggleLibrary(): Promise<void> {
  const current = song.value
  if (!current || savingLibrary.value) return
  if (!auth.isAuthenticated) {
    await router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }

  savingLibrary.value = true
  libraryError.value = null
  try {
    if (current.inLibrary) {
      await library.removeFromLibrary(current.id)
      current.inLibrary = false
    } else {
      await library.addToLibrary(current.id)
      current.inLibrary = true
    }
  } catch (cause) {
    libraryError.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    savingLibrary.value = false
  }
}

const posterUrl = computed(() => song.value?.posterUrl ?? null)
const backdropStyle = computed(() =>
  posterUrl.value ? { backgroundImage: `url(${JSON.stringify(posterUrl.value)})` } : {},
)

const formatLabel = computed(() => {
  switch (lyrics.value?.format) {
    case 'enhanced-lrc':
      return 'Word-synced · enhanced LRC'
    case 'lrc':
      return 'Line-synced · LRC'
    case 'plain':
      return 'Unsynced · plain text'
    default:
      return 'No lyrics loaded'
  }
})

const sourceLabel = computed(() => lyrics.value?.providerLabel ?? '—')

const plainLines = computed(() => {
  if (lyrics.value?.format !== 'plain') return []
  return lyrics.value.content
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
})

const queueSubtitle = computed(() =>
  queue.value.length ? `${queue.value.length} tracks in the current queue` : 'No queue loaded yet.',
)

async function chooseQueue(index: number): Promise<void> {
  playlistOpen.value = false
  await store.playFromQueue(index)
}

async function togglePlay(): Promise<void> {
  await store.togglePlayback()
}

function stopPlayback(): void {
  store.stopPlayback()
}

function seekTo(ms: number): void {
  store.seek(ms)
}

function setVolume(value: number): void {
  store.setVolume(value)
}

function toggleMute(): void {
  store.toggleMute()
}

function stamp(index: number): void {
  engine.setLineTime(index, currentTimeMs.value)
}

function nudge(index: number, deltaMs: number): void {
  engine.nudgeLine(index, deltaMs)
}

function setTime(index: number, ms: number): void {
  engine.setLineTime(index, ms)
}

function seekLine(index: number): void {
  engine.seekToLine(index)
}

function updateText(index: number, text: string): void {
  engine.setLineText(index, text)
}

function addLine(afterIndex: number): void {
  engine.addLine(afterIndex, currentTimeMs.value)
}

function removeLineAt(index: number): void {
  engine.removeLineAt(index)
}

function discardEdits(): void {
  if (!dirty.value) return
  if (!window.confirm('Discard all unsaved lyric text and timing edits for this song?')) return
  engine.resetLyrics()
}

async function saveLyrics(): Promise<void> {
  const content = engine.serializeCurrent()
  if (!content) return
  try {
    await store.saveLyrics(content)
    engine.markSaved()
  } catch {
    // store.saveError carries the server message for the inline warning.
  }
}

function pickLyricFile(): void {
  lyricFile.value?.click()
}

async function onLyricFileChange(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    await store.uploadLyricsFile(file)
  } catch {
    // Inline saveError reports validation/provider problems.
  } finally {
    input.value = ''
  }
}

async function restoreCanonical(): Promise<void> {
  if (
    !window.confirm(
      'Remove your saved lyric edits and restore the original catalogue lyrics for this song?',
    )
  ) {
    return
  }
  try {
    await store.deleteMyLyrics()
  } catch {
    // Inline saveError reports the failure.
  }
}

async function reloadTrack(): Promise<void> {
  if (song.value) await store.load(song.value.id)
}

async function ensureQueue(songId: string): Promise<void> {
  if (library.items.length === 0) await library.fetchTracks()
  if (store.queue.length === 0 || !store.queue.some((entry) => entry.id === songId)) {
    const source = library.inLibrary.length > 0 ? library.inLibrary : library.items
    store.setQueue(source, songId)
  }
}

void watch(
  () => route.params.songId,
  (songId) => {
    if (typeof songId === 'string' && songId) {
      shareOpen.value = false
      void store.load(songId)
      void ensureQueue(songId)
    }
  },
  { immediate: true },
)
</script>

<template>
  <section class="player-view">
    <Transition name="poster-fade">
      <div v-if="posterUrl" :key="posterUrl" class="poster-backdrop" aria-hidden="true">
        <div class="poster-backdrop__image" :style="backdropStyle"></div>
        <div class="poster-backdrop__veil"></div>
      </div>
    </Transition>

    <div v-if="status === 'missing'" class="state-card">
      <h1>Track not found</h1>
      <p>
        <code>{{ requestedSongId }}</code> is not in your library or the public catalogue.
      </p>
      <RouterLink class="button" to="/library">Back to the library</RouterLink>
    </div>

    <div v-else-if="status === 'error'" class="state-card state-card--error">
      <h1>Could not load the player</h1>
      <p>{{ error }}</p>
      <button class="button" type="button" @click="store.load(requestedSongId)">Retry</button>
    </div>

    <div v-else-if="!song" class="player-card player-card--skeleton" aria-busy="true">
      <div class="skeleton skeleton--title"></div>
      <div class="skeleton skeleton--line"></div>
      <div class="skeleton skeleton--stage"></div>
    </div>

    <template v-else>
      <article class="player-card player-card--track">
        <header class="track-header">
          <PosterArt
            class="track-header__poster"
            :url="posterUrl"
            :title="song.title"
            :artist="song.artist"
            size="lg"
            :show-caption="false"
          />

          <div class="track-header__main">
            <div>
              <div class="track-header__eyebrow-row">
                <p class="track-header__eyebrow">Now playing</p>
                <div class="track-header__tools">
                  <button
                    class="icon-button"
                    :class="{ 'icon-button--saved': isSaved }"
                    type="button"
                    :disabled="savingLibrary || !song"
                    :aria-label="isSaved ? 'Remove from your library' : 'Save to your library'"
                    :aria-pressed="isSaved"
                    :title="
                      auth.isAuthenticated
                        ? isSaved
                          ? 'Remove from your library'
                          : 'Save to your library'
                        : 'Sign in to save this track'
                    "
                    @click="toggleLibrary"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path
                        d="M6 4.5h12a1.5 1.5 0 0 1 1.5 1.5v14L12 15.6 4.5 20V6A1.5 1.5 0 0 1 6 4.5Z"
                        :fill="isSaved ? 'currentColor' : 'none'"
                        stroke="currentColor"
                        stroke-width="1.8"
                        stroke-linejoin="round"
                      />
                    </svg>
                  </button>
                  <DownloadMenu :track-id="song.id" />
                  <button
                    v-if="song.canShare"
                    class="icon-button"
                    type="button"
                    aria-label="Share this track"
                    title="Share"
                    @click="shareOpen = true"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path
                        d="M12 15V4m0 0 3.5 3.5M12 4 8.5 7.5M5 14v5a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-5"
                        fill="none"
                        stroke="currentColor"
                        stroke-width="1.8"
                        stroke-linecap="round"
                        stroke-linejoin="round"
                      />
                    </svg>
                  </button>
                </div>
              </div>
              <h1 class="track-header__title">{{ song.title }}</h1>
              <p class="track-header__artist">
                {{ song.artist }}<span v-if="song.album"> · {{ song.album }}</span>
              </p>
            </div>

            <div class="track-header__badges">
              <span class="badge">{{ formatLabel }}</span>
              <span class="badge badge--source">{{ sourceLabel }}</span>
            </div>

            <div class="track-header__actions">
              <button class="button button--ghost" type="button" @click="playlistOpen = true">
                Playlist
                <span v-if="queue.length" class="button__count">{{ queue.length }}</span>
              </button>
              <button
                class="button button--primary"
                type="button"
                :disabled="!isSynced"
                :aria-pressed="editorOpen"
                @click="store.toggleEditor()"
              >
                {{ editorOpen ? 'Close lyric editor' : 'Edit lyrics & timings' }}
              </button>
              <button
                class="button button--ghost"
                type="button"
                :disabled="!dirty || saving"
                @click="saveLyrics"
              >
                {{ saving ? 'Saving…' : 'Save lyrics' }}
              </button>
              <button class="button button--ghost" type="button" @click="pickLyricFile">
                Upload .lrc
              </button>
              <button
                v-if="song.lyricsSource === 'user'"
                class="button button--ghost"
                type="button"
                title="Delete your saved lyric edits and load the original catalogue lyrics"
                @click="restoreCanonical"
              >
                Restore original lyrics
              </button>
              <input
                ref="lyricFile"
                class="visually-hidden"
                type="file"
                accept=".lrc,.txt,text/plain"
                @change="onLyricFileChange"
              />
            </div>
          </div>
        </header>

        <div v-if="audioError" class="inline-warning" role="alert">
          {{ audioError }}
        </div>
        <div v-if="saveError" class="inline-warning" role="alert">{{ saveError }}</div>
        <div v-if="libraryError" class="inline-warning" role="alert">{{ libraryError }}</div>
        <div v-if="error && status === 'ready'" class="inline-warning" role="alert">
          {{ error }}
          <button class="inline-warning__action" type="button" @click="reloadTrack">Retry</button>
        </div>
      </article>

      <MediaPlayer
        :pinned="editorOpen"
        :poster-url="posterUrl"
        :title="song.title"
        :artist="song.artist"
        :current-time-ms="currentTimeMs"
        :duration-ms="durationMs"
        :is-playing="isPlaying"
        :volume="volume"
        :muted="muted"
        :can-previous="queue.length > 0"
        :can-next="queue.length > 0"
        :shuffle="shuffle"
        :repeat="repeat"
        @toggle="togglePlay"
        @stop="stopPlayback"
        @seek="seekTo"
        @volume="setVolume"
        @toggle-mute="toggleMute"
        @previous="store.previousTrack()"
        @next="store.nextTrack()"
        @toggle-shuffle="store.toggleShuffle()"
        @cycle-repeat="store.cycleRepeat()"
      />

      <article v-show="!editorOpen" class="player-card player-card--lyrics">
        <div class="lyrics-wrap">
          <div
            v-if="isSynced"
            :key="`stage-${lyricsEpoch}`"
            ref="lyricsEl"
            class="lyrics-stage"
            aria-label="Synchronized lyrics"
          ></div>

          <div
            v-else-if="lyrics?.format === 'plain'"
            class="lyrics-stage lyrics-stage--plain"
            aria-label="Unsynced lyrics"
          >
            <p v-for="(line, index) in plainLines" :key="index">{{ line }}</p>
          </div>

          <div v-else class="lyrics-stage lyrics-stage--empty">
            <p>Synced lyrics are not available for this track.</p>
            <p class="muted">The audio still plays, and the editor stays disabled.</p>
            <button class="button button--ghost" type="button" @click="pickLyricFile">
              Upload .lrc
            </button>
          </div>
        </div>

        <footer class="player-card__footer">
          <span v-if="lyrics?.wordTimed" class="footer-note">
            Word-level timings are active. The demo track exercises this path on every word.
          </span>
          <span v-else class="footer-note">
            Click any lyric line to seek. Drag the progress bar to scrub the track.
          </span>
          <span v-if="dirty" class="footer-note footer-note--dirty"
            >Unsaved lyric &amp; timing edits</span
          >
        </footer>
      </article>

      <SidePanel
        :open="playlistOpen"
        title="Up next"
        :subtitle="queueSubtitle"
        @close="playlistOpen = false"
      >
        <p v-if="queue.length === 0" class="muted">
          Play a track from the library to build a queue.
        </p>
        <ol v-else class="queue-list">
          <li v-for="(entry, index) in queue" :key="entry.id">
            <button
              class="queue-row"
              :class="{ 'queue-row--active': index === queueIndex }"
              type="button"
              @click="chooseQueue(index)"
            >
              <span class="queue-row__index">{{ index + 1 }}</span>
              <PosterArt
                class="queue-row__poster"
                :url="entry.posterUrl"
                :title="entry.title"
                :artist="entry.artist"
                size="sm"
                :show-caption="false"
              />
              <span class="queue-row__meta">
                <span class="queue-row__title">{{ entry.title }}</span>
                <span class="queue-row__artist">{{ entry.artist }}</span>
              </span>
              <span class="queue-row__state">
                {{
                  index === queueIndex && isPlaying
                    ? 'Playing'
                    : formatClock(entry.durationSeconds * 1000)
                }}
              </span>
            </button>
          </li>
        </ol>
      </SidePanel>

      <TimingEditor
        v-if="editorOpen"
        :open="editorOpen"
        :disabled="!isSynced || editorLines.length === 0"
        :lines="editorLines"
        :current-index="currentIndex"
        :current-time-ms="currentTimeMs"
        :dirty="dirty"
        :format-label="formatLabel"
        :can-restore-original="song.lyricsSource === 'user'"
        @close="store.toggleEditor()"
        @discard="discardEdits"
        @restore-original="restoreCanonical"
        @stamp="stamp"
        @nudge="nudge"
        @seek="seekLine"
        @set-time="setTime"
        @update-text="updateText"
        @add-line="addLine"
        @remove-line="removeLineAt"
      />

      <ShareDialog :open="shareOpen" :track="song" @close="shareOpen = false" />
    </template>
  </section>
</template>
