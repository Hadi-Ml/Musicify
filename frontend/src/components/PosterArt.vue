<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    url?: string | null
    title: string
    artist?: string
    size?: 'sm' | 'md' | 'lg'
    showCaption?: boolean
  }>(),
  {
    url: null,
    artist: '',
    size: 'md',
    showCaption: true,
  },
)

const failed = ref(false)

const initials = computed(() => {
  const words = props.title
    .split(/\s+/)
    .map((word) => word.replace(/[^a-z0-9]/gi, ''))
    .filter(Boolean)
  if (words.length === 0) return 'M'
  return words
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? '')
    .join('')
})

const posterStyle = computed(() => ({
  '--poster-image': props.url && !failed.value ? `url(${JSON.stringify(props.url)})` : 'none',
}))

watch(
  () => props.url,
  () => {
    failed.value = false
  },
)
</script>

<template>
  <div class="poster-art" :class="`poster-art--${size}`" :style="posterStyle">
    <div class="poster-art__glow" aria-hidden="true"></div>
    <div class="poster-art__frame">
      <img
        v-if="url && !failed"
        class="poster-art__image"
        :src="url"
        :alt="`${title} cover art`"
        loading="lazy"
        @error="failed = true"
      />
      <div
        v-else
        class="poster-art__placeholder"
        role="img"
        :aria-label="`${title} placeholder artwork`"
      >
        <span class="poster-art__initials">{{ initials }}</span>
        <span class="poster-art__placeholder-label">Artwork</span>
      </div>

      <div v-if="showCaption" class="poster-art__caption">
        <span class="poster-art__title">{{ title }}</span>
        <span v-if="artist" class="poster-art__artist">{{ artist }}</span>
      </div>
    </div>
  </div>
</template>
