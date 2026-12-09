<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { RouterLink, useRoute } from 'vue-router'

import MediaPlayer from '@/components/MediaPlayer.vue'
import PosterArt from '@/components/PosterArt.vue'
import TimingEditor from '@/components/TimingEditor.vue'
import { useLyricEngine } from '@/composables/useLyricEngine'
import { usePosterTheme } from '@/composables/usePosterTheme'
import { useWaveform } from '@/composables/useWaveform'
import { SONG_CATALOG } from '@/data/songs'
import { usePlayerStore } from '@/stores/player'

const route = useRoute()
const store = usePlayerStore()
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
  waveformPeaks,
  waveformStatus,
  themeEpoch,
  editorOpen,
  editorLines,
  dirty,
  requestedSongId,
} = storeToRefs(store)

const audioEl = ref<HTMLAudioElement | null>(null)
const lyricsEl = ref<HTMLElement | null>(null)

const engine = useLyricEngine({ audioEl, lyricsEl })

const posterUrl = computed(() => song.value?.posterUrl ?? null)
const themeSeed = computed(() => song.value?.id ?? requestedSongId.value)
const backdropStyle = computed(() =>
  posterUrl.value ? { backgroundImage: `url(${JSON.stringify(posterUrl.value)})` } : {},
)

usePosterTheme(posterUrl, themeSeed, () => store.bumpTheme())
useWaveform()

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

async function togglePlay(): Promise<void> {
  const audio = audioEl.value
  if (!audio) return
  if (!audio.paused) {
    audio.pause()
    return
  }
  try {
    await audio.play()
  } catch (cause) {
    store.setAudioError(cause instanceof Error ? cause.message : String(cause))
  }
}

function stopPlayback(): void {
  const audio = audioEl.value
  if (!audio) return
  audio.pause()
  audio.currentTime = 0
  store.setPlayback({ currentTimeMs: 0 })
}

function seekTo(ms: number): void {
  const audio = audioEl.value
  if (!audio) return
  const max = durationMs.value > 0 ? durationMs.value : ms
  audio.currentTime = Math.min(Math.max(ms, 0), max) / 1000
}

function setVolume(value: number): void {
  const audio = audioEl.value
  if (!audio) return
  const next = Math.min(1, Math.max(0, value))
  audio.volume = next
  audio.muted = next === 0
}

function toggleMute(): void {
  const audio = audioEl.value
  if (!audio) return
  audio.muted = !audio.muted
  if (!audio.muted && audio.volume === 0) audio.volume = 0.6
}

function stamp(index: number): void {
  const audio = audioEl.value
  if (!audio) return
  engine.setLineTime(index, audio.currentTime * 1000)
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

function resetLyrics(): void {
  if (!window.confirm('Discard all lyric text and timing edits for this song?')) return
  engine.resetLyrics()
}

async function refreshLyrics(): Promise<void> {
  if (
    dirty.value &&
    !window.confirm('Refreshing lyrics also discards your local text and timing edits. Continue?')
  ) {
    return
  }
  await store.refreshLyrics()
}

void watch(
  () => route.params.songId,
  (songId) => {
    if (typeof songId === 'string' && songId) void store.load(songId)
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

    <nav class="song-nav" aria-label="Demo tracks">
      <span class="song-nav__label">Samples</span>
      <RouterLink
        v-for="entry in SONG_CATALOG"
        :key="entry.id"
        :to="`/player/${entry.id}`"
        class="song-chip"
      >
        <span class="song-chip__title">{{ entry.title }}</span>
        <span class="song-chip__artist">{{ entry.artist }}</span>
      </RouterLink>
    </nav>

    <div v-if="status === 'missing'" class="state-card">
      <h1>Song not found</h1>
      <p>
        <code>{{ requestedSongId }}</code> is not in the Phase 1 mock catalogue.
      </p>
      <RouterLink class="button" to="/player/wonderland">Open WONDERLAND</RouterLink>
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
              <p class="track-header__eyebrow">Now playing</p>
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
              <button
                class="button button--primary"
                type="button"
                :disabled="!isSynced"
                :aria-pressed="editorOpen"
                @click="store.toggleEditor()"
              >
                {{ editorOpen ? 'Close lyric editor' : 'Edit lyrics & timings' }}
              </button>
              <button class="button button--ghost" type="button" @click="refreshLyrics">
                Refresh lyrics
              </button>
            </div>
          </div>
        </header>

        <div v-if="audioError" class="inline-warning" role="alert">
          {{ audioError }}
        </div>
        <div v-if="error && status === 'ready'" class="inline-warning" role="alert">
          {{ error }}
          <button class="inline-warning__action" type="button" @click="refreshLyrics">Retry</button>
        </div>

        <audio
          :key="`${song.id}-${lyricsEpoch}`"
          ref="audioEl"
          class="audio-element"
          :src="song.audioUrl"
          preload="metadata"
        ></audio>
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
        :peaks="waveformPeaks"
        :waveform-status="waveformStatus"
        :theme-key="themeEpoch"
        @toggle="togglePlay"
        @stop="stopPlayback"
        @seek="seekTo"
        @volume="setVolume"
        @toggle-mute="toggleMute"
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
            <button class="button button--ghost" type="button" @click="refreshLyrics">
              Try again
            </button>
          </div>
        </div>

        <footer class="player-card__footer">
          <span v-if="lyrics?.wordTimed" class="footer-note">
            Word-level timings are active. The demo track exercises this path on every word.
          </span>
          <span v-else class="footer-note">
            Click any lyric line to seek. Use the timeline to scrub the poster-tinted waveform.
          </span>
          <span v-if="dirty" class="footer-note footer-note--dirty"
            >Local lyric &amp; timing edits applied</span
          >
        </footer>
      </article>

      <TimingEditor
        v-if="editorOpen"
        :open="editorOpen"
        :disabled="!isSynced || editorLines.length === 0"
        :lines="editorLines"
        :current-index="currentIndex"
        :current-time-ms="currentTimeMs"
        :dirty="dirty"
        :format-label="formatLabel"
        @close="store.toggleEditor()"
        @stamp="stamp"
        @nudge="nudge"
        @seek="seekLine"
        @set-time="setTime"
        @update-text="updateText"
        @add-line="addLine"
        @remove-line="removeLineAt"
        @reset="resetLyrics"
      />
    </template>
  </section>
</template>
