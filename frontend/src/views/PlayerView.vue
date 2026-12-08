<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { RouterLink, useRoute } from 'vue-router'

import { useLyricEngine } from '@/composables/useLyricEngine'
import { SONG_CATALOG } from '@/data/songs'
import { usePlayerStore } from '@/stores/player'
import TimingEditor from '@/components/TimingEditor.vue'
import { formatClock } from '@/utils/time'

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
  editorOpen,
  editorLines,
  dirty,
  requestedSongId,
} = storeToRefs(store)

const audioEl = ref<HTMLAudioElement | null>(null)
const lyricsEl = ref<HTMLElement | null>(null)

const engine = useLyricEngine({ audioEl, lyricsEl })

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

const trackDuration = computed(() => {
  const known = durationMs.value > 0 ? durationMs.value : (song.value?.durationSeconds ?? 0) * 1000
  return known > 0 ? formatClock(known) : '0:00'
})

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

function seek(index: number): void {
  engine.seekToLine(index)
}

function resetTimings(): void {
  if (!window.confirm('Discard all timing edits for this song?')) return
  engine.resetLineTimes()
}

async function refreshLyrics(): Promise<void> {
  if (
    dirty.value &&
    !window.confirm('Refreshing lyrics also discards your local timing edits. Continue?')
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
      <article class="player-card">
        <header class="track-header">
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
        </header>

        <audio
          :key="`${song.id}-${lyricsEpoch}`"
          ref="audioEl"
          class="audio-element"
          :src="song.audioUrl"
          controls
          preload="metadata"
        ></audio>

        <div class="transport">
          <span class="transport__clock">
            {{ formatClock(currentTimeMs) }} <span class="transport__separator">/</span>
            {{ trackDuration }}
          </span>
          <div class="transport__actions">
            <button
              class="button button--primary"
              type="button"
              :disabled="!isSynced"
              :aria-pressed="editorOpen"
              @click="store.toggleEditor()"
            >
              {{ editorOpen ? 'Close timing editor' : 'Edit timings' }}
            </button>
            <button class="button button--ghost" type="button" @click="refreshLyrics">
              Refresh lyrics
            </button>
          </div>
        </div>

        <div v-if="audioError" class="inline-warning" role="alert">
          {{ audioError }}
        </div>
        <div v-if="error && status === 'ready'" class="inline-warning" role="alert">
          {{ error }}
          <button class="inline-warning__action" type="button" @click="refreshLyrics">Retry</button>
        </div>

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
            Click any lyric line to seek. Line-level timing is the Phase 1 minimum.
          </span>
          <span v-if="dirty" class="footer-note footer-note--dirty"
            >Local timing edits applied</span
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
        @seek="seek"
        @set-time="setTime"
        @reset="resetTimings"
      />
    </template>
  </section>
</template>
