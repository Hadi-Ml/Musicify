import { onBeforeUnmount, watch, type Ref } from 'vue'

import {
  extractPalette,
  fallbackPalette,
  hashHue,
  themeToCssVars,
  type ThemePalette,
} from '@/utils/palette'

function cssUrl(url: string): string {
  return `url("${url.replace(/["\\]/g, '\\$&')}")`
}

function applyVars(vars: Record<string, string>): void {
  const root = document.documentElement
  for (const [name, value] of Object.entries(vars)) {
    root.style.setProperty(name, value)
  }
}

function applyPosterImage(url: string | null | undefined): void {
  document.documentElement.style.setProperty('--poster-image', url ? cssUrl(url) : 'none')
}

/** Remove the inline palette so the stylesheet's default theme takes over. */
export function clearPosterTheme(): void {
  const root = document.documentElement
  for (const name of Object.keys(themeToCssVars(fallbackPalette('musicify')))) {
    root.style.removeProperty(name)
  }
  root.style.removeProperty('--poster-image')
}

/**
 * Load the current poster, sample it on a tiny canvas and publish a
 * contrast-safe palette as CSS variables. Falls back to a stable hue derived
 * from the song id when artwork is missing or canvas access is blocked.
 *
 * When ``active`` resolves to false (no track loaded), every inline variable is
 * removed so the page returns to its own default theme.
 */
export function usePosterTheme(
  posterUrl: Ref<string | null | undefined>,
  seed: Ref<string>,
  active?: Ref<boolean>,
  onApplied?: () => void,
): void {
  let token = 0

  function apply(palette: ThemePalette): void {
    applyVars(themeToCssVars(palette))
    onApplied?.()
  }

  async function load(url: string | null | undefined, seedValue: string): Promise<void> {
    const current = (token += 1)
    apply(fallbackPalette(seedValue || 'musicify'))
    applyPosterImage(url)
    if (!url) return

    const image = new Image()
    image.decoding = 'async'
    image.crossOrigin = 'anonymous'
    image.src = url

    try {
      await image.decode()
    } catch {
      if (current !== token) return
      apply(fallbackPalette(seedValue || 'musicify'))
      applyPosterImage(null)
      return
    }

    if (current !== token) return

    try {
      const size = 56
      const canvas = document.createElement('canvas')
      canvas.width = size
      canvas.height = size
      const context = canvas.getContext('2d', { willReadFrequently: true })
      if (!context) throw new Error('Canvas 2D context is unavailable')
      context.drawImage(image, 0, 0, size, size)
      const pixels = context.getImageData(0, 0, size, size).data
      if (current !== token) return
      apply(extractPalette(pixels, hashHue(seedValue || 'musicify')))
    } catch {
      if (current !== token) return
      apply(fallbackPalette(seedValue || 'musicify'))
    }
  }

  watch(
    () => [posterUrl.value, seed.value, active?.value ?? true] as const,
    ([url, seedValue, isActive]) => {
      if (!isActive) {
        token += 1
        clearPosterTheme()
        return
      }
      void load(url, seedValue)
    },
    { immediate: true },
  )

  onBeforeUnmount(() => {
    token += 1
    clearPosterTheme()
  })
}
