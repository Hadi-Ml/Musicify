<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { RouterLink, useRoute } from 'vue-router'

import PosterArt from '@/components/PosterArt.vue'
import SeekBar from '@/components/SeekBar.vue'
import { useMediaSession } from '@/composables/useMediaSession'
import { useAuthStore } from '@/stores/auth'
import { usePlayerStore } from '@/stores/player'
import { formatClock } from '@/utils/time'

const route = useRoute()
const store = usePlayerStore()
const auth = useAuthStore()
const {
  song,
  isPlaying,
  currentTimeMs,
  durationMs,
  volume,
  muted,
  currentLyricLine,
  shuffle,
  repeat,
  queue,
  queueIndex,
} = storeToRefs(store)

const audioEl = ref<HTMLAudioElement | null>(null)
const expanded = ref(false)
// Publish track metadata and wire OS/lock-screen transport buttons back to the
// same shared store that drives the in-page player.
useMediaSession(store)
// The full player and the standalone share page own their own audio element.
// `/share` redirects through Django to the `/listen` SPA route, so both names
// hide the pinned bar. It stays visible on every other route.
const pinnedBarHidden = computed(
  () => route.name === 'player' || route.name === 'listen' || route.name === 'share',
)

const repeatLabel = computed(() => {
  if (repeat.value === 'one') return 'Repeat one'
  if (repeat.value === 'all') return 'Repeat queue'
  return 'Repeat off'
})
const queueLabel = computed(() =>
  queueIndex.value >= 0 && queue.value.length > 0
    ? `${queueIndex.value + 1} / ${queue.value.length}`
    : '',
)

function applySource(): void {
  const audio = audioEl.value
  const url = song.value?.audioUrl
  if (!audio || !url) return
  if (audio.getAttribute('src') === url) return

  audio.src = url
  audio.load()
  if (!store.playIntent) return
  void audio.play().catch(() => {
    // Browsers may refuse autoplay after an async fetch; the user can press play.
  })
}

function onTimeUpdate(): void {
  const audio = audioEl.value
  if (!audio) return
  store.setPlayback({
    currentTimeMs: audio.currentTime * 1000,
    durationMs:
      Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration * 1000 : undefined,
    isPlaying: !audio.paused,
  })
}

function onLoadedMetadata(): void {
  const audio = audioEl.value
  if (!audio) return
  if (Number.isFinite(audio.duration) && audio.duration > 0) {
    store.setPlayback({ durationMs: audio.duration * 1000 })
  }
  applySource()
}

function onPlay(): void {
  store.setPlayback({ isPlaying: true })
}

function onPause(): void {
  store.setPlayback({ isPlaying: false })
}

function onVolumeChange(): void {
  const audio = audioEl.value
  if (!audio) return
  store.setPlayback({ volume: audio.volume, muted: audio.muted })
}

function onAudioError(): void {
  const code = audioEl.value?.error?.code
  store.setAudioError(
    code
      ? `Audio could not be loaded (media error ${code}). The stored file may be missing.`
      : 'Audio could not be loaded.',
  )
}

function onVolumeInput(event: Event): void {
  store.setVolume(Number((event.target as HTMLInputElement).value))
}

onMounted(async () => {
  store.registerAudio(audioEl.value)
  await store.hydrate()
  applySource()
})

onBeforeUnmount(() => {
  store.registerAudio(null)
})

watch(() => song.value?.audioUrl, applySource)
</script>

<template>
  <aside
    v-show="!pinnedBarHidden"
    class="global-player"
    :class="{ 'global-player--idle': !song, 'global-player--expanded': expanded }"
    aria-label="Persistent player"
  >
    <template v-if="song">
      <div class="global-player__progress">
        <SeekBar
          class="global-player__seek"
          :current-time-ms="currentTimeMs"
          :duration-ms="durationMs"
          @seek="store.seek($event)"
        />
      </div>

      <div class="global-player__body">
        <component
          :is="auth.isAuthenticated ? RouterLink : 'div'"
          class="global-player__track"
          :to="auth.isAuthenticated ? `/player/${song.id}` : undefined"
        >
          <PosterArt
            class="global-player__poster"
            :url="song.posterUrl"
            :title="song.title"
            :artist="song.artist"
            size="sm"
            :show-caption="false"
          />
          <span class="global-player__info">
            <span class="global-player__title">{{ song.title }}</span>
            <span class="global-player__artist">{{ song.artist }}</span>
            <span class="global-player__lyric" :class="{ 'is-empty': !currentLyricLine }">
              {{ currentLyricLine || 'Synced lyrics will appear here' }}
            </span>
          </span>
        </component>
        <p class="visually-hidden" role="status" aria-live="polite" aria-atomic="true">
          Now playing {{ song.title }} by {{ song.artist }}
        </p>

        <div class="global-player__controls">
          <button
            class="media-control"
            type="button"
            title="Previous track"
            aria-label="Previous track"
            @click="store.previousTrack()"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path d="M7 5h2v14H7zM20 5v14L10 12z" />
            </svg>
          </button>

          <button
            class="media-control media-control--play"
            type="button"
            :aria-label="isPlaying ? 'Pause' : 'Play'"
            @click="store.togglePlayback()"
          >
            <svg
              v-if="isPlaying"
              viewBox="0 0 24 24"
              aria-hidden="true"
              class="media-control__icon"
            >
              <rect x="6" y="5" width="4" height="14" rx="1.2" />
              <rect x="14" y="5" width="4" height="14" rx="1.2" />
            </svg>
            <svg v-else viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path d="M8 5.2v13.6L19 12z" />
            </svg>
          </button>

          <button
            class="media-control"
            type="button"
            title="Next track"
            aria-label="Next track"
            @click="store.nextTrack()"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path d="M15 5h2v14h-2zM4 5v14l10-7z" />
            </svg>
          </button>

          <button
            class="media-control"
            :class="{ 'is-active': shuffle }"
            type="button"
            :title="shuffle ? 'Shuffle on' : 'Shuffle off'"
            aria-label="Toggle shuffle"
            :aria-pressed="shuffle"
            @click="store.toggleShuffle()"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path
                d="M4 7h3.5l9 10H20M4 17h3.5l3-3.4M14 8.5L16.5 7H20M17 4l3 3-3 3M17 14l3 3-3 3"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>

          <button
            class="media-control global-player__repeat"
            :class="{ 'is-active': repeat !== 'off' }"
            type="button"
            :title="repeatLabel"
            :aria-label="repeatLabel"
            @click="store.cycleRepeat()"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path
                d="M5 8h11a3 3 0 0 1 3 3v1M19 16H8a3 3 0 0 1-3-3v-1M16 5l3 3-3 3M8 13l-3 3 3 3"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            <span v-if="repeat === 'one'" class="global-player__repeat-one">1</span>
          </button>

          <button
            class="media-control global-player__stop"
            type="button"
            title="Stop and close the player"
            aria-label="Stop playback and close the player"
            @click="store.reset()"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <rect x="6.5" y="6.5" width="11" height="11" rx="1.6" />
            </svg>
          </button>
        </div>

        <div class="global-player__meta">
          <span v-if="queueLabel" class="global-player__queue">{{ queueLabel }}</span>
          <span class="global-player__clock">
            <strong>{{ formatClock(currentTimeMs) }}</strong>
            <span>/</span>
            {{ formatClock(durationMs) }}
          </span>
          <button
            class="media-control media-control--mute"
            type="button"
            :title="muted ? 'Unmute' : 'Mute'"
            :aria-label="muted ? 'Unmute' : 'Mute'"
            :aria-pressed="muted"
            @click="store.toggleMute()"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path d="M4 9v6h4l5 4V5L8 9H4z" />
              <path
                v-if="!muted"
                d="M16 8.4a5 5 0 0 1 0 7.2M18.5 5.9a8.5 8.5 0 0 1 0 12.2"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
              />
              <path
                v-else
                d="M16.5 9.5l5 5m0-5l-5 5"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
              />
            </svg>
          </button>
          <input
            class="global-player__volume"
            type="range"
            min="0"
            max="1"
            step="0.01"
            :value="muted ? 0 : volume"
            aria-label="Volume"
            @input="onVolumeInput"
          />
          <button
            class="media-control global-player__expand"
            type="button"
            :aria-expanded="expanded"
            :aria-label="expanded ? 'Collapse player details' : 'Expand player details'"
            @click="expanded = !expanded"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path
                :d="expanded ? 'M6 15l6-6 6 6' : 'M6 9l6 6 6-6'"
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
    </template>
  </aside>

  <audio
    ref="audioEl"
    class="visually-hidden"
    preload="auto"
    @timeupdate="onTimeUpdate"
    @loadedmetadata="onLoadedMetadata"
    @play="onPlay"
    @pause="onPause"
    @ended="store.handleEnded()"
    @volumechange="onVolumeChange"
    @error="onAudioError"
  ></audio>
</template>
