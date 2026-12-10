<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

import { downloadUrl, type DownloadFormat } from '@/api/client'

const props = withDefaults(
  defineProps<{
    trackId: string
    lyrics?: 'mine' | 'canonical'
    shareToken?: string
    /** Hide the "Both files" action when only one format makes sense. */
    both?: boolean
  }>(),
  {
    lyrics: 'mine',
    shareToken: '',
    both: true,
  },
)

const open = ref(false)
const triggerEl = ref<HTMLButtonElement | null>(null)
const panelEl = ref<HTMLElement | null>(null)
const position = ref({ top: 0, left: 0 })

function updatePosition(): void {
  const rect = triggerEl.value?.getBoundingClientRect()
  if (!rect) return
  const width = Math.min(258, window.innerWidth - 16)
  const height = 220
  let top = rect.bottom + 8
  if (top + height > window.innerHeight - 8) top = Math.max(8, rect.top - height - 8)
  const left = Math.min(Math.max(8, rect.right - width), window.innerWidth - width - 8)
  position.value = { top, left }
}

function toggleMenu(): void {
  open.value = !open.value
  if (open.value) void nextTick(updatePosition)
}

function download(format: DownloadFormat): void {
  const anchor = document.createElement('a')
  anchor.href = downloadUrl(props.trackId, {
    lyrics: props.lyrics,
    format,
    share: props.shareToken || undefined,
  })
  anchor.rel = 'noopener'
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
}

function downloadOne(format: DownloadFormat): void {
  open.value = false
  download(format)
}

function downloadBoth(): void {
  open.value = false
  // Browsers count simultaneous downloads as pop-ups; spacing the two clicks
  // keeps the normal "allow multiple downloads" prompt predictable.
  download('mp3')
  window.setTimeout(() => download('lrc'), 500)
}

function onPointerDown(event: PointerEvent): void {
  if (!open.value) return
  const target = event.target as Node
  if (triggerEl.value?.contains(target) || panelEl.value?.contains(target)) return
  open.value = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && open.value) open.value = false
}

function onViewportChange(): void {
  if (open.value) updatePosition()
}

onMounted(() => {
  document.addEventListener('pointerdown', onPointerDown)
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', onViewportChange)
  window.addEventListener('scroll', onViewportChange, true)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown)
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
})
</script>

<template>
  <div class="media-menu">
    <button
      ref="triggerEl"
      class="icon-button media-menu__trigger"
      type="button"
      :aria-expanded="open"
      aria-haspopup="menu"
      aria-label="Download track"
      title="Download"
      @click="toggleMenu"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M12 4v10m0 0 4-4m-4 4-4-4M5 19h14"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </button>

    <Teleport to="body">
      <Transition name="menu">
        <div
          v-if="open"
          ref="panelEl"
          class="media-menu__panel"
          role="menu"
          aria-label="Download options"
          :style="{ top: `${position.top}px`, left: `${position.left}px` }"
        >
          <p class="media-menu__title">Download</p>
          <button
            class="media-menu__option"
            type="button"
            role="menuitem"
            @click="downloadOne('mp3')"
          >
            <span class="media-menu__option-label">Music file</span>
            <span class="media-menu__option-hint">MP3 with the lyrics embedded</span>
          </button>
          <button
            class="media-menu__option"
            type="button"
            role="menuitem"
            @click="downloadOne('lrc')"
          >
            <span class="media-menu__option-label">Lyrics file</span>
            <span class="media-menu__option-hint">LRC named to match the MP3</span>
          </button>
          <button
            v-if="both"
            class="media-menu__option"
            type="button"
            role="menuitem"
            @click="downloadBoth"
          >
            <span class="media-menu__option-label">Both files</span>
            <span class="media-menu__option-hint">One MP3 and one LRC, ready to pair</span>
          </button>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>
