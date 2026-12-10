<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import { createShareLink, uploadSharePoster } from '@/api/client'
import { fileStem, firstLyricLine } from '@/utils/sharePoster'

interface ShareTrack {
  id: string
  title: string
  artist: string
  album?: string
  posterUrl: string | null
  lyrics?: { content: string } | null
}

const props = defineProps<{
  open: boolean
  track: ShareTrack | null
}>()

const emit = defineEmits<{
  close: []
}>()

const link = ref<string | null>(null)
const shareToken = ref<string | null>(null)
const expiresAt = ref<string | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const copied = ref(false)
const posterReady = ref(false)
const posterUploading = ref(false)
const canvasEl = ref<HTMLCanvasElement | null>(null)

let copiedTimer: ReturnType<typeof setTimeout> | null = null
let uploadedToken: string | null = null
let uploadInFlight = false

const posterName = computed(() => {
  if (!props.track) return 'Musicify poster.png'
  return `${fileStem(props.track.title, props.track.artist)}.png`
})

const lyricLine = computed(() => firstLyricLine(props.track?.lyrics?.content))

const expiresLabel = computed(() => {
  if (!expiresAt.value) return ''
  const date = new Date(expiresAt.value)
  if (Number.isNaN(date.getTime())) return ''
  return `This link stays valid until ${date.toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })}.`
})

async function ensureLink(): Promise<void> {
  if (!props.track || link.value) return
  loading.value = true
  error.value = null
  try {
    const { share } = await createShareLink(props.track.id)
    link.value = `${window.location.origin}/share/${share.token}`
    shareToken.value = share.token
    uploadedToken = null
    expiresAt.value = share.expires_at
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    loading.value = false
  }
}

async function copyLink(): Promise<void> {
  if (!link.value) return
  try {
    await navigator.clipboard.writeText(link.value)
  } catch {
    selectLink()
    document.execCommand('copy')
  }
  copied.value = true
  if (copiedTimer) clearTimeout(copiedTimer)
  copiedTimer = setTimeout(() => (copied.value = false), 1800)
}

function selectLink(): void {
  const input = document.querySelector<HTMLInputElement>('.share-modal__link input')
  input?.select()
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number,
): void {
  ctx.beginPath()
  ctx.moveTo(x + radius, y)
  ctx.arcTo(x + width, y, x + width, y + height, radius)
  ctx.arcTo(x + width, y + height, x, y + height, radius)
  ctx.arcTo(x, y + height, x, y, radius)
  ctx.arcTo(x, y, x + width, y, radius)
  ctx.closePath()
}

function drawCover(
  ctx: CanvasRenderingContext2D,
  image: HTMLImageElement,
  x: number,
  y: number,
  width: number,
  height: number,
): void {
  const scale = Math.max(width / image.width, height / image.height)
  const drawWidth = image.width * scale
  const drawHeight = image.height * scale
  ctx.drawImage(
    image,
    x + (width - drawWidth) / 2,
    y + (height - drawHeight) / 2,
    drawWidth,
    drawHeight,
  )
}

function wrapLines(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
  maxLines: number,
): string[] {
  const words = text.split(/\s+/).filter(Boolean)
  const lines: string[] = []
  let current = ''
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word
    if (ctx.measureText(candidate).width <= maxWidth || !current) {
      current = candidate
    } else {
      lines.push(current)
      current = word
      if (lines.length === maxLines) break
    }
  }
  if (current && lines.length < maxLines) lines.push(current)
  return lines
}

function sameOriginMedia(url: string | null): string | null {
  if (!url) return null
  try {
    const parsed = new URL(url, window.location.origin)
    // Route API media through the page origin so the canvas stays untainted
    // even when the API is served from another host during development.
    if (parsed.pathname.startsWith('/api/')) return parsed.pathname + parsed.search
    return url
  } catch {
    return url
  }
}

function loadImage(url: string | null): Promise<HTMLImageElement | null> {
  const src = sameOriginMedia(url)
  if (!src) return Promise.resolve(null)
  return new Promise((resolve) => {
    const image = new Image()
    image.crossOrigin = 'anonymous'
    image.onload = () => resolve(image)
    image.onerror = () => resolve(null)
    image.src = src
  })
}

async function drawPoster(): Promise<void> {
  const canvas = canvasEl.value
  const track = props.track
  if (!canvas || !track) return
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  posterReady.value = false
  const width = canvas.width
  const height = canvas.height
  const cover = await loadImage(track.posterUrl)

  ctx.clearRect(0, 0, width, height)
  ctx.fillStyle = '#07080c'
  ctx.fillRect(0, 0, width, height)

  if (cover) {
    ctx.save()
    ctx.filter = 'blur(54px) saturate(1.4)'
    drawCover(ctx, cover, -80, -80, width + 160, height + 160)
    ctx.restore()
  } else {
    const backdrop = ctx.createRadialGradient(width * 0.2, 0, 0, width * 0.2, 0, width)
    backdrop.addColorStop(0, 'rgba(109, 40, 217, 0.85)')
    backdrop.addColorStop(0.55, 'rgba(34, 211, 238, 0.25)')
    backdrop.addColorStop(1, 'rgba(7, 8, 12, 0)')
    ctx.fillStyle = backdrop
    ctx.fillRect(0, 0, width, height)
  }

  const veil = ctx.createLinearGradient(0, 0, 0, height)
  veil.addColorStop(0, 'rgba(7, 8, 12, 0.35)')
  veil.addColorStop(0.42, 'rgba(7, 8, 12, 0.55)')
  veil.addColorStop(1, 'rgba(7, 8, 12, 0.96)')
  ctx.fillStyle = veil
  ctx.fillRect(0, 0, width, height)

  // Brand row
  ctx.fillStyle = '#d8ccff'
  ctx.beginPath()
  ctx.arc(84, 96, 12, 0, Math.PI * 2)
  ctx.fill()
  ctx.fillStyle = '#edf0f8'
  ctx.font = "700 34px 'Inter', system-ui, sans-serif"
  ctx.textBaseline = 'middle'
  ctx.fillText('Musicify', 112, 98)
  ctx.fillStyle = 'rgba(237, 240, 248, 0.55)'
  ctx.font = "600 22px 'Inter', system-ui, sans-serif"
  ctx.textAlign = 'right'
  ctx.fillText('SYNCED LYRICS', width - 84, 98)
  ctx.textAlign = 'left'

  // Cover art
  const coverSize = 720
  const coverX = (width - coverSize) / 2
  const coverY = 190
  ctx.save()
  ctx.shadowColor = 'rgba(0, 0, 0, 0.55)'
  ctx.shadowBlur = 60
  ctx.shadowOffsetY = 24
  roundRect(ctx, coverX, coverY, coverSize, coverSize, 36)
  ctx.fillStyle = '#151925'
  ctx.fill()
  ctx.restore()

  ctx.save()
  roundRect(ctx, coverX, coverY, coverSize, coverSize, 36)
  ctx.clip()
  if (cover) {
    drawCover(ctx, cover, coverX, coverY, coverSize, coverSize)
  } else {
    const fallback = ctx.createLinearGradient(
      coverX,
      coverY,
      coverX + coverSize,
      coverY + coverSize,
    )
    fallback.addColorStop(0, '#6d28d9')
    fallback.addColorStop(1, '#22d3ee')
    ctx.fillStyle = fallback
    ctx.fillRect(coverX, coverY, coverSize, coverSize)
    const initials = track.title
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((word) => word[0]?.toUpperCase() ?? '')
      .join('')
    ctx.fillStyle = 'rgba(255, 255, 255, 0.88)'
    ctx.font = "800 210px 'Inter', system-ui, sans-serif"
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText(initials || 'M', width / 2, coverY + coverSize / 2)
    ctx.textAlign = 'left'
    ctx.textBaseline = 'alphabetic'
  }
  ctx.restore()

  // Track identity
  const textX = 84
  const textWidth = width - textX * 2
  let cursorY = coverY + coverSize + 96
  ctx.textAlign = 'left'
  ctx.textBaseline = 'alphabetic'
  ctx.fillStyle = '#edf0f8'
  ctx.font = "700 60px 'Inter', system-ui, sans-serif"
  const titleLines = wrapLines(ctx, track.title, textWidth, 2)
  for (const line of titleLines) {
    ctx.fillText(line, textX, cursorY)
    cursorY += 72
  }

  cursorY += 8
  ctx.fillStyle = 'rgba(182, 187, 204, 0.9)'
  ctx.font = "500 34px 'Inter', system-ui, sans-serif"
  const artistLine = [track.artist, track.album].filter(Boolean).join(' · ')
  ctx.fillText(
    wrapLines(ctx, artistLine || 'Unknown artist', textWidth, 1)[0] ?? '',
    textX,
    cursorY,
  )

  // A single lyric line, like the quote card in a streaming share sheet.
  if (lyricLine.value) {
    cursorY += 92
    ctx.fillStyle = '#a78bfa'
    ctx.fillRect(textX, cursorY - 44, 56, 5)
    ctx.fillStyle = '#d8ccff'
    ctx.font = "italic 500 34px 'Inter', system-ui, sans-serif"
    const lyricLines = wrapLines(ctx, `“${lyricLine.value}”`, textWidth, 2)
    for (const line of lyricLines) {
      ctx.fillText(line, textX, cursorY)
      cursorY += 48
    }
  }

  // Footer
  ctx.fillStyle = 'rgba(140, 146, 168, 0.85)'
  ctx.font = "500 24px 'Inter', system-ui, sans-serif"
  ctx.fillText('musicify · lyrics stay with the music', textX, height - 72)

  posterReady.value = true
}

function posterBlob(): Promise<Blob | null> {
  return new Promise((resolve) => {
    const canvas = canvasEl.value
    if (!canvas) return resolve(null)
    try {
      canvas.toBlob((blob) => resolve(blob), 'image/png')
    } catch {
      // A cross-origin cover that did not send CORS headers taints the canvas.
      resolve(null)
    }
  })
}

async function downloadPoster(): Promise<void> {
  const blob = await posterBlob()
  if (!blob) return
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = posterName.value
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

/**
 * Share the public link through the phone's own share sheet. The link preview
 * is rendered from the server's Open Graph tags (which point at the uploaded
 * poster), so the poster travels with the link instead of as a loose file.
 */
async function sharePoster(): Promise<void> {
  if (!link.value || !props.track) return
  const shareData: ShareData = {
    title: `${props.track.title} — ${props.track.artist}`,
    text: 'Listen with synced lyrics on Musicify.',
    url: link.value,
  }
  if (typeof navigator.share === 'function') {
    try {
      await navigator.share(shareData)
      return
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === 'AbortError') return
    }
  }
  await copyLink()
}

/** Upload the canvas poster so link previews show it instead of plain artwork. */
async function uploadPoster(): Promise<void> {
  const token = shareToken.value
  if (!token || !posterReady.value || uploadInFlight || uploadedToken === token) return
  const blob = await posterBlob()
  if (!blob) {
    uploadedToken = token
    return
  }
  uploadInFlight = true
  posterUploading.value = true
  try {
    await uploadSharePoster(token, blob)
  } catch {
    // A failed upload is not fatal: the OG tags fall back to the cover art.
  } finally {
    uploadedToken = token
    uploadInFlight = false
    posterUploading.value = false
  }
}

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    if (copiedTimer) clearTimeout(copiedTimer)
    copied.value = false
    void ensureLink()
    await nextTick()
    void drawPoster()
  },
)

watch(
  () => props.track?.id,
  async () => {
    if (!props.open) return
    link.value = null
    shareToken.value = null
    expiresAt.value = null
    posterReady.value = false
    posterUploading.value = false
    uploadedToken = null
    void ensureLink()
    await nextTick()
    void drawPoster()
  },
)

watch([posterReady, link], () => {
  void uploadPoster()
})

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && props.open) emit('close')
}

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  if (copiedTimer) clearTimeout(copiedTimer)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div v-if="open" class="share-modal" @click.self="emit('close')">
        <div class="share-modal__card" role="dialog" aria-modal="true" aria-label="Share track">
          <header class="share-modal__header">
            <div>
              <p class="track-header__eyebrow">Share</p>
              <h2 class="share-modal__title">Share “{{ track?.title }}”</h2>
            </div>
            <button
              class="icon-button"
              type="button"
              aria-label="Close share dialog"
              @click="emit('close')"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path
                  d="M6 6l12 12M18 6L6 18"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="2"
                  stroke-linecap="round"
                />
              </svg>
            </button>
          </header>

          <p class="share-modal__blurb">
            Anyone with this link can listen to your music and its synced lyrics.
          </p>

          <div v-if="error" class="inline-warning" role="alert">{{ error }}</div>
          <p v-else-if="loading" class="muted">Creating a read-only link…</p>

          <div v-else-if="link" class="share-modal__link">
            <input :value="link" readonly aria-label="Share link" @focus="selectLink" />
            <button class="button button--primary" type="button" @click="copyLink">
              {{ copied ? 'Copied' : 'Copy link' }}
            </button>
          </div>
          <p v-if="expiresLabel" class="share-modal__hint">{{ expiresLabel }}</p>

          <div class="share-poster">
            <div class="share-poster__frame">
              <canvas
                ref="canvasEl"
                width="1080"
                height="1350"
                class="share-poster__canvas"
                aria-label="Share poster preview"
              ></canvas>
            </div>
            <div class="share-poster__body">
              <p class="share-poster__heading">Share card</p>
              <p class="muted share-poster__copy">
                The link preview uses this poster. Sharing opens your phone’s share sheet with the
                link, not a loose image file.
              </p>
              <div class="share-poster__actions">
                <button
                  class="button button--primary"
                  type="button"
                  :disabled="!posterReady || posterUploading"
                  @click="sharePoster"
                >
                  {{ posterUploading ? 'Preparing…' : 'Share poster' }}
                </button>
                <button
                  class="button button--ghost"
                  type="button"
                  :disabled="!posterReady"
                  @click="downloadPoster"
                >
                  Save image
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
