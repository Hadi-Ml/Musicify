<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import DownloadMenu from '@/components/DownloadMenu.vue'
import PosterArt from '@/components/PosterArt.vue'
import SeekBar from '@/components/SeekBar.vue'
import { getSharedTrack, type ApiSharedTrack } from '@/api/client'
import { usePlayerStore } from '@/stores/player'
import { parseTimedLyrics, type TimedLyricLine } from '@/utils/lrc'
import { formatClock } from '@/utils/time'

const route = useRoute()
const player = usePlayerStore()
const token = String(route.params.token ?? '')

const track = ref<ApiSharedTrack | null>(null)
const status = ref<'loading' | 'ready' | 'error'>('loading')
const error = ref<string | null>(null)

const audioEl = ref<HTMLAudioElement | null>(null)
const lyricsEl = ref<HTMLElement | null>(null)
const currentMs = ref(0)
const durationMs = ref(0)
const isPlaying = ref(false)

const lyrics = computed(() => track.value?.lyrics ?? null)
const timedLines = computed<TimedLyricLine[]>(() => {
  const content = lyrics.value?.content
  if (!content || lyrics.value?.format === 'plain') return []
  return parseTimedLyrics(content)
})
const plainLines = computed(() => {
  const content = lyrics.value?.content
  if (!content) return []
  if (lyrics.value?.format === 'plain') {
    return content
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter(Boolean)
  }
  if (timedLines.value.length > 0) return []
  return content
    .split(/\r?\n/)
    .map((line) =>
      line
        .replace(/\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]/g, '')
        .replace(/<\d{1,3}:\d{2}(?:[.:]\d{1,3})?>/g, '')
        .trim(),
    )
    .filter(Boolean)
})

const activeIndex = computed(() => {
  let found = -1
  for (const [index, line] of timedLines.value.entries()) {
    if (line.timeMs > currentMs.value) break
    found = index
  }
  return found
})

function onTimeUpdate(): void {
  currentMs.value = (audioEl.value?.currentTime ?? 0) * 1000
}

function onLoadedMetadata(): void {
  const seconds = audioEl.value?.duration ?? 0
  durationMs.value =
    Number.isFinite(seconds) && seconds > 0
      ? seconds * 1000
      : (track.value?.durationSeconds ?? 0) * 1000
}

async function togglePlay(): Promise<void> {
  const audio = audioEl.value
  if (!audio) return
  if (audio.paused) await audio.play().catch(() => undefined)
  else audio.pause()
}

function seekTo(ms: number): void {
  const audio = audioEl.value
  if (!audio) return
  const max = durationMs.value > 0 ? durationMs.value : ms
  const target = Math.max(0, Math.min(ms, max))
  try {
    audio.currentTime = target / 1000
  } catch {
    return
  }
  currentMs.value = target
}

function seekBy(deltaMs: number): void {
  seekTo(currentMs.value + deltaMs)
}

watch(activeIndex, async (index) => {
  if (index < 0) return
  await nextTick()
  const container = lyricsEl.value
  const active = container?.querySelector<HTMLElement>('.shared-lyric--active')
  if (!container || !active) return
  // Scroll only the lyric stage; scrollIntoView would also move the page.
  container.scrollTo({
    top: Math.max(0, active.offsetTop - container.clientHeight / 2 + active.clientHeight / 2),
    behavior: 'smooth',
  })
})

onMounted(async () => {
  // A share page is standalone; avoid two audio elements playing at once.
  if (player.song) player.stopPlayback()
  try {
    track.value = await getSharedTrack(token)
    durationMs.value = (track.value.durationSeconds ?? 0) * 1000
    status.value = 'ready'
    document.title = `${track.value.title} — ${track.value.artist} · Musicify`
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
    status.value = 'error'
  }
})

onBeforeUnmount(() => {
  audioEl.value?.pause()
})
</script>

<template>
  <section class="library-view">
    <header class="library-hero">
      <div>
        <p class="track-header__eyebrow">Shared track</p>
        <h1>{{ track?.title || 'Private link' }}</h1>
        <p class="muted">
          Stream with synced lyrics, or download the MP3 and matching LRC. This link is read-only.
        </p>
      </div>
    </header>

    <div v-if="status === 'loading'" class="state-card" aria-busy="true">
      <p class="muted">Loading the shared track…</p>
    </div>

    <div v-else-if="status === 'error'" class="state-card state-card--error">
      <h1>This link is no longer available</h1>
      <p>{{ error }}</p>
    </div>

    <article v-else-if="track" class="player-card library-panel shared-page">
      <div class="track-header">
        <PosterArt
          class="track-header__poster"
          :url="track.posterUrl"
          :title="track.title"
          :artist="track.artist"
          size="lg"
          :show-caption="false"
        />
        <div class="track-header__main">
          <div>
            <h2 class="track-header__title">{{ track.title }}</h2>
            <p class="track-header__artist">
              {{ track.artist || 'Unknown artist'
              }}<span v-if="track.album"> · {{ track.album }}</span>
            </p>
          </div>
          <div class="track-header__actions">
            <DownloadMenu
              :track-id="track.id"
              lyrics="canonical"
              :share-token="token"
              :both="false"
            />
          </div>
        </div>
      </div>

      <template v-if="track.audioUrl">
        <div class="shared-transport">
          <button
            class="media-control media-control--play"
            type="button"
            :aria-label="isPlaying ? 'Pause' : 'Play'"
            @click="togglePlay"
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
            class="media-control media-control--skip"
            type="button"
            title="Back 10 seconds"
            aria-label="Back 10 seconds"
            @click="seekBy(-10_000)"
          >
            −10
          </button>
          <button
            class="media-control media-control--skip"
            type="button"
            title="Forward 10 seconds"
            aria-label="Forward 10 seconds"
            @click="seekBy(10_000)"
          >
            +10
          </button>

          <SeekBar
            class="shared-transport__seek"
            :current-time-ms="currentMs"
            :duration-ms="durationMs"
            @seek="seekTo"
          />

          <span class="media-player__clock shared-transport__clock">
            <strong>{{ formatClock(currentMs) }}</strong>
            <span>/</span>
            {{ formatClock(durationMs) }}
          </span>
        </div>

        <audio
          ref="audioEl"
          class="visually-hidden"
          :src="track.audioUrl"
          preload="metadata"
          @timeupdate="onTimeUpdate"
          @loadedmetadata="onLoadedMetadata"
          @play="isPlaying = true"
          @pause="isPlaying = false"
          @ended="isPlaying = false"
        >
          Your browser does not support audio playback.
        </audio>

        <div class="lyrics-wrap shared-lyrics-wrap">
          <div
            v-if="timedLines.length"
            ref="lyricsEl"
            class="lyrics-stage shared-lyrics"
            aria-label="Synchronized lyrics"
          >
            <button
              v-for="(line, index) in timedLines"
              :key="`${line.timeMs}-${index}`"
              class="shared-lyric"
              :class="{
                'shared-lyric--passed': index < activeIndex,
                'shared-lyric--active': index === activeIndex,
              }"
              type="button"
              @click="seekTo(line.timeMs)"
            >
              {{ line.text }}
            </button>
          </div>

          <div
            v-else-if="plainLines.length"
            class="lyrics-stage lyrics-stage--plain"
            aria-label="Unsynced lyrics"
          >
            <p v-for="(line, index) in plainLines" :key="index">{{ line }}</p>
          </div>

          <div v-else class="lyrics-stage lyrics-stage--empty">
            <p>Lyrics are not available for this track.</p>
            <p class="muted">The audio still streams; only the lyric sheet is missing.</p>
          </div>
        </div>
      </template>
      <p v-else class="inline-warning">The shared audio file is no longer available.</p>
    </article>
  </section>
</template>
