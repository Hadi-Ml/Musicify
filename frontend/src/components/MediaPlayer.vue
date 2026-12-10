<script setup lang="ts">
import PosterArt from '@/components/PosterArt.vue'
import SeekBar from '@/components/SeekBar.vue'
import type { RepeatMode } from '@/stores/player'
import { formatClock } from '@/utils/time'

withDefaults(
  defineProps<{
    posterUrl?: string | null
    title: string
    artist: string
    currentTimeMs: number
    durationMs: number
    isPlaying: boolean
    volume: number
    muted: boolean
    pinned?: boolean
    canPrevious?: boolean
    canNext?: boolean
    shuffle?: boolean
    repeat?: RepeatMode
  }>(),
  {
    posterUrl: null,
    pinned: false,
    canPrevious: false,
    canNext: false,
    shuffle: false,
    repeat: 'off',
  },
)

const emit = defineEmits<{
  toggle: []
  stop: []
  seek: [ms: number]
  volume: [value: number]
  toggleMute: []
  previous: []
  next: []
  toggleShuffle: []
  cycleRepeat: []
}>()

function onVolumeInput(event: Event): void {
  emit('volume', Number((event.target as HTMLInputElement).value))
}
</script>

<template>
  <section
    class="media-player"
    :class="{ 'media-player--pinned': pinned }"
    aria-label="Media player"
  >
    <PosterArt
      class="media-player__poster"
      :url="posterUrl"
      :title="title"
      :artist="artist"
      size="sm"
      :show-caption="false"
    />

    <div class="media-player__main">
      <div class="media-player__top">
        <div class="media-player__now">
          <span class="media-player__eyebrow">Now playing</span>
          <span class="media-player__title">{{ title }}</span>
          <span class="media-player__artist">{{ artist }}</span>
        </div>

        <div class="media-player__controls">
          <button
            class="media-control"
            type="button"
            title="Previous track"
            aria-label="Previous track"
            :disabled="!canPrevious"
            @click="emit('previous')"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <path d="M7 5h2v14H7zM20 5v14L10 12z" />
            </svg>
          </button>

          <button
            class="media-control media-control--skip"
            type="button"
            title="Back 10 seconds"
            aria-label="Back 10 seconds"
            @click="emit('seek', Math.max(0, currentTimeMs - 10_000))"
          >
            −10
          </button>

          <button
            class="media-control media-control--play"
            type="button"
            :aria-label="isPlaying ? 'Pause' : 'Play'"
            @click="emit('toggle')"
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
            title="Forward 10 seconds"
            aria-label="Forward 10 seconds"
            @click="
              emit('seek', Math.min(durationMs || currentTimeMs + 10_000, currentTimeMs + 10_000))
            "
          >
            +10
          </button>

          <button
            class="media-control"
            type="button"
            title="Next track"
            aria-label="Next track"
            :disabled="!canNext"
            @click="emit('next')"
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
            @click="emit('toggleShuffle')"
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
            class="media-control media-player__repeat"
            :class="{ 'is-active': repeat !== 'off' }"
            type="button"
            :title="
              repeat === 'one' ? 'Repeat one' : repeat === 'all' ? 'Repeat queue' : 'Repeat off'
            "
            aria-label="Cycle repeat mode"
            @click="emit('cycleRepeat')"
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
            <span v-if="repeat === 'one'" class="media-player__repeat-one">1</span>
          </button>

          <button
            class="media-control media-control--stop"
            type="button"
            title="Stop"
            aria-label="Stop"
            @click="emit('stop')"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true" class="media-control__icon">
              <rect x="6" y="6" width="12" height="12" rx="1.5" />
            </svg>
          </button>
        </div>

        <div class="media-player__meta">
          <span class="media-player__clock">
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
            @click="emit('toggleMute')"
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
            class="media-player__volume"
            type="range"
            min="0"
            max="1"
            step="0.01"
            :value="muted ? 0 : volume"
            aria-label="Volume"
            @input="onVolumeInput"
          />
        </div>
      </div>

      <SeekBar
        class="media-player__seek"
        :current-time-ms="currentTimeMs"
        :duration-ms="durationMs"
        @seek="emit('seek', $event)"
      />
    </div>
  </section>
</template>
