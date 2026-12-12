<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import type { ApiCardTrack } from '@/api/client'
import PosterArt from '@/components/PosterArt.vue'
import { formatClock } from '@/utils/time'

const props = withDefaults(
  defineProps<{
    track: ApiCardTrack
    playing?: boolean
    canOpen?: boolean
  }>(),
  { playing: false, canOpen: false },
)

defineEmits<{ play: [track: ApiCardTrack] }>()

const duration = computed(() => formatClock(props.track.durationSeconds * 1000))
</script>

<template>
  <article class="song-card" :class="{ 'song-card--playing': playing }">
    <div class="song-card__art">
      <PosterArt
        :url="track.posterUrl"
        :title="track.title"
        :artist="track.artist"
        size="md"
        :show-caption="false"
      />

      <button
        class="song-card__play"
        type="button"
        :aria-label="playing ? `Pause ${track.title}` : `Play ${track.title}`"
        @click="$emit('play', track)"
      >
        <svg v-if="playing" viewBox="0 0 24 24" aria-hidden="true">
          <rect x="6" y="5" width="4" height="14" rx="1.2" />
          <rect x="14" y="5" width="4" height="14" rx="1.2" />
        </svg>
        <svg v-else viewBox="0 0 24 24" aria-hidden="true">
          <path d="M8 5.2v13.6L19 12z" />
        </svg>
      </button>

      <span v-if="track.genres?.length || track.genre" class="song-card__genre">
        {{ track.genres?.length ? track.genres.join(' · ') : track.genre }}
      </span>
    </div>

    <div class="song-card__body">
      <RouterLink v-if="canOpen" class="song-card__title" :to="`/player/${track.id}`">
        {{ track.title }}
      </RouterLink>
      <span v-else class="song-card__title">{{ track.title }}</span>

      <p class="song-card__artist">
        {{ track.artist || 'Unknown artist' }}
        <span v-if="track.album"> · {{ track.album }}</span>
      </p>

      <div class="song-card__meta">
        <span>{{ duration }}</span>
        <span v-if="track.inLibrary" class="badge badge--source">In your library</span>
      </div>
    </div>
  </article>
</template>
