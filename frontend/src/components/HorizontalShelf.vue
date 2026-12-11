<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    label: string
    listClass?: string
  }>(),
  { listClass: 'home-row' },
)

const list = ref<HTMLUListElement | null>(null)
const canLeft = ref(false)
const canRight = ref(false)
let resizeObserver: ResizeObserver | null = null
let mutationObserver: MutationObserver | null = null

// Drag-to-scroll state. Clicking a card without moving still works because the
// click is only suppressed once the pointer has travelled past a small slop.
const DRAG_SLOP = 5
let dragging = false
let moved = false
let suppressClick = false
let startX = 0
let startScroll = 0

function update(): void {
  const element = list.value
  if (!element) return
  canLeft.value = element.scrollLeft > 4
  canRight.value = element.scrollLeft + element.clientWidth < element.scrollWidth - 4
}

function scrollBy(direction: -1 | 1): void {
  const element = list.value
  if (!element) return
  element.scrollBy({
    left: direction * Math.max(element.clientWidth * 0.78, 240),
    behavior: 'smooth',
  })
}

function onPointerDown(event: PointerEvent): void {
  const element = list.value
  // Keep native touch/trackpad scrolling; only add grab-drag for a mouse/pen.
  if (!element || event.pointerType === 'touch' || event.button !== 0) return
  dragging = true
  moved = false
  startX = event.clientX
  startScroll = element.scrollLeft
  window.addEventListener('pointermove', onPointerMove, { passive: false })
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('pointercancel', onPointerUp)
}

function onPointerMove(event: PointerEvent): void {
  const element = list.value
  if (!dragging || !element) return
  const delta = event.clientX - startX
  if (!moved && Math.abs(delta) > DRAG_SLOP) {
    moved = true
    element.classList.add('is-dragging')
  }
  if (!moved) return
  event.preventDefault()
  element.scrollLeft = startScroll - delta
  update()
}

function onPointerUp(): void {
  const element = list.value
  dragging = false
  element?.classList.remove('is-dragging')
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerUp)
  if (moved) {
    suppressClick = true
    // Let the synthetic click pass first, then re-enable card navigation.
    requestAnimationFrame(() => {
      suppressClick = false
    })
  }
  moved = false
}

function onClickCapture(event: MouseEvent): void {
  if (!suppressClick) return
  event.preventDefault()
  event.stopPropagation()
  suppressClick = false
}

onMounted(() => {
  update()
  window.addEventListener('resize', update)
  resizeObserver = new ResizeObserver(update)
  mutationObserver = new MutationObserver(update)
  if (list.value) {
    resizeObserver.observe(list.value)
    mutationObserver.observe(list.value, { childList: true })
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', update)
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerUp)
  resizeObserver?.disconnect()
  mutationObserver?.disconnect()
})
</script>

<template>
  <div class="media-shelf">
    <ul
      ref="list"
      class="media-shelf__list"
      :class="props.listClass"
      :aria-label="props.label"
      @scroll.passive="update"
      @pointerdown="onPointerDown"
      @click.capture="onClickCapture"
      @dragstart.prevent
    >
      <slot />
    </ul>

    <button
      v-show="canLeft"
      class="media-shelf__arrow media-shelf__arrow--left"
      type="button"
      :aria-label="`Scroll ${props.label} left`"
      @click="scrollBy(-1)"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M15 5l-7 7 7 7"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </button>

    <button
      v-show="canRight"
      class="media-shelf__arrow media-shelf__arrow--right"
      type="button"
      :aria-label="`Scroll ${props.label} right`"
      @click="scrollBy(1)"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path
          d="M9 5l7 7-7 7"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </button>
  </div>
</template>
