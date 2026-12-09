<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { formatClock } from '@/utils/time'
import { resamplePeaks } from '@/utils/waveform'

const props = withDefaults(
  defineProps<{
    peaks: number[]
    currentTimeMs: number
    durationMs: number
    disabled?: boolean
    loading?: boolean
    failed?: boolean
    themeKey?: number
    compact?: boolean
  }>(),
  {
    disabled: false,
    loading: false,
    failed: false,
    themeKey: 0,
    compact: false,
  },
)

const emit = defineEmits<{
  seek: [ms: number]
}>()

const wrapEl = ref<HTMLElement | null>(null)
const canvasEl = ref<HTMLCanvasElement | null>(null)
const dragging = ref(false)

let observer: ResizeObserver | null = null

function progressRatio(): number {
  if (props.durationMs <= 0) return 0
  return Math.min(1, Math.max(0, props.currentTimeMs / props.durationMs))
}

function placeholderPeaks(count: number): number[] {
  return Array.from({ length: count }, (_, index) => {
    const a = Math.abs(Math.sin(index * 0.37 + 0.8))
    const b = Math.abs(Math.cos(index * 0.11 + 0.3))
    return 0.12 + 0.62 * Math.sqrt(a * b)
  })
}

function roundedBar(
  context: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number,
): void {
  const r = Math.min(radius, width / 2, height / 2)
  context.beginPath()
  context.moveTo(x + r, y)
  context.lineTo(x + width - r, y)
  context.quadraticCurveTo(x + width, y, x + width, y + r)
  context.lineTo(x + width, y + height - r)
  context.quadraticCurveTo(x + width, y + height, x + width - r, y + height)
  context.lineTo(x + r, y + height)
  context.quadraticCurveTo(x, y + height, x, y + height - r)
  context.lineTo(x, y + r)
  context.quadraticCurveTo(x, y, x + r, y)
  context.closePath()
  context.fill()
}

function draw(): void {
  const canvas = canvasEl.value
  if (!canvas) return

  const bounds = canvas.getBoundingClientRect()
  const cssWidth = Math.max(1, bounds.width)
  const cssHeight = Math.max(1, bounds.height)
  const dpr = Math.min(2, window.devicePixelRatio || 1)

  if (
    canvas.width !== Math.round(cssWidth * dpr) ||
    canvas.height !== Math.round(cssHeight * dpr)
  ) {
    canvas.width = Math.round(cssWidth * dpr)
    canvas.height = Math.round(cssHeight * dpr)
  }

  const context = canvas.getContext('2d')
  if (!context) return
  context.setTransform(dpr, 0, 0, dpr, 0, 0)
  context.clearRect(0, 0, cssWidth, cssHeight)

  const computed = getComputedStyle(canvas)
  const accent = computed.getPropertyValue('--accent').trim() || '#a78bfa'
  const accent2 = computed.getPropertyValue('--accent-2').trim() || '#22d3ee'
  const accentRgb = computed.getPropertyValue('--accent-rgb').trim() || '167, 139, 250'

  const bars = Math.max(24, Math.floor(cssWidth / 4.4))
  const values = props.peaks.length > 0 ? resamplePeaks(props.peaks, bars) : placeholderPeaks(bars)
  const gap = 1.4
  const barWidth = Math.max(1, (cssWidth - gap * (bars - 1)) / bars)
  const baseline = cssHeight - 2
  const maxHeight = cssHeight - 7
  const ratio = progressRatio()

  context.fillStyle = `rgba(${accentRgb}, 0.2)`
  values.forEach((value, index) => {
    const height = Math.max(1.5, value * maxHeight)
    roundedBar(context, index * (barWidth + gap), baseline - height, barWidth, height, barWidth / 2)
  })

  const split = ratio * cssWidth
  if (split > 0) {
    context.save()
    context.beginPath()
    context.rect(0, 0, split, cssHeight)
    context.clip()

    const gradient = context.createLinearGradient(0, 0, cssWidth, 0)
    gradient.addColorStop(0, accent)
    gradient.addColorStop(1, accent2)
    context.fillStyle = gradient
    values.forEach((value, index) => {
      const height = Math.max(1.5, value * maxHeight)
      roundedBar(
        context,
        index * (barWidth + gap),
        baseline - height,
        barWidth,
        height,
        barWidth / 2,
      )
    })
    context.restore()
  }

  const playheadX = Math.min(cssWidth - 0.75, Math.max(0.75, split))
  context.save()
  context.strokeStyle = accent2
  context.globalAlpha = ratio > 0 ? 0.9 : 0.4
  context.lineWidth = 1.5
  context.beginPath()
  context.moveTo(playheadX, 1)
  context.lineTo(playheadX, cssHeight - 1)
  context.stroke()
  context.fillStyle = accent2
  context.beginPath()
  context.arc(playheadX, 2.5, 2.5, 0, Math.PI * 2)
  context.fill()
  context.restore()
}

function seekFromEvent(event: PointerEvent): void {
  const canvas = canvasEl.value
  if (!canvas || props.disabled) return
  const bounds = canvas.getBoundingClientRect()
  const ratio = Math.min(1, Math.max(0, (event.clientX - bounds.left) / bounds.width))
  emit('seek', ratio * props.durationMs)
}

function onPointerDown(event: PointerEvent): void {
  if (props.disabled) return
  const canvas = canvasEl.value
  if (!canvas) return
  dragging.value = true
  canvas.setPointerCapture(event.pointerId)
  seekFromEvent(event)
}

function onPointerMove(event: PointerEvent): void {
  if (dragging.value) seekFromEvent(event)
}

function onPointerUp(event: PointerEvent): void {
  const canvas = canvasEl.value
  dragging.value = false
  if (canvas?.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId)
}

function nudge(deltaMs: number): void {
  if (props.disabled) return
  const next = Math.min(Math.max(props.currentTimeMs + deltaMs, 0), props.durationMs || 0)
  emit('seek', next)
}

function onKeydown(event: KeyboardEvent): void {
  if (props.disabled) return
  const duration = props.durationMs > 0 ? props.durationMs : 0

  switch (event.key) {
    case 'ArrowLeft':
      event.preventDefault()
      nudge(-5000)
      break
    case 'ArrowRight':
      event.preventDefault()
      nudge(5000)
      break
    case 'PageDown':
      event.preventDefault()
      nudge(-15000)
      break
    case 'PageUp':
      event.preventDefault()
      nudge(15000)
      break
    case 'Home':
      event.preventDefault()
      emit('seek', 0)
      break
    case 'End':
      event.preventDefault()
      emit('seek', duration)
      break
    default:
      break
  }
}

watch(
  [
    () => props.peaks,
    () => props.currentTimeMs,
    () => props.durationMs,
    () => props.themeKey,
    () => props.loading,
  ],
  () => draw(),
)

onMounted(() => {
  observer = new ResizeObserver(() => draw())
  if (wrapEl.value) observer.observe(wrapEl.value)
  draw()
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
})
</script>

<template>
  <div ref="wrapEl" class="waveform" :class="{ 'waveform--compact': compact }">
    <canvas
      ref="canvasEl"
      class="waveform__canvas"
      role="slider"
      tabindex="0"
      aria-label="Audio timeline"
      :aria-valuemin="0"
      :aria-valuemax="Math.round(durationMs)"
      :aria-valuenow="Math.round(currentTimeMs)"
      :aria-valuetext="`${formatClock(currentTimeMs)} of ${formatClock(durationMs)}`"
      :aria-disabled="disabled"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
      @pointercancel="onPointerUp"
      @keydown="onKeydown"
    ></canvas>

    <div v-if="loading" class="waveform__overlay waveform__overlay--loading">
      <span class="waveform__pulse"></span>
      Building waveform…
    </div>
    <div v-else-if="failed" class="waveform__overlay waveform__overlay--failed">
      Waveform unavailable
    </div>
  </div>
</template>
