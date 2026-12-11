/**
 * Poster-driven theme extraction.
 *
 * The player needs a dark, readable UI regardless of the artwork, so the
 * extractor only borrows hues from the poster; saturation and lightness are
 * normalised for contrast. Everything is pure so it can be unit-tested with a
 * synthetic pixel buffer instead of a canvas.
 */

export interface ThemePalette {
  /** UI accent sampled from the artwork. */
  accent: string
  accentRgb: string
  accentStrong: string
  accentStrongRgb: string
  /** Second accent used for status, word highlights and waveform progress. */
  accent2: string
  accent2Rgb: string
  accentDeep: string
  accentDeepRgb: string
  accentSoft: string
  accentFaint: string
  bg: string
  bgSoft: string
  panel: string
  panelStrong: string
  panelRaised: string
  glow: string
  primaryHue: number
}

interface Hsl {
  h: number
  s: number
  l: number
}

interface Rgb {
  r: number
  g: number
  b: number
}

const HUE_BUCKETS = 36
const BUCKET_SIZE = 360 / HUE_BUCKETS

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max)
}

export function rgbToHsl({ r, g, b }: Rgb): Hsl {
  const red = r / 255
  const green = g / 255
  const blue = b / 255
  const max = Math.max(red, green, blue)
  const min = Math.min(red, green, blue)
  const delta = max - min
  const l = (max + min) / 2
  if (delta === 0) return { h: 0, s: 0, l }

  const s = delta / (1 - Math.abs(2 * l - 1))
  let h: number
  if (max === red) h = ((green - blue) / delta) % 6
  else if (max === green) h = (blue - red) / delta + 2
  else h = (red - green) / delta + 4

  h *= 60
  if (h < 0) h += 360
  return { h, s, l }
}

export function hslToRgb({ h, s, l }: Hsl): Rgb {
  const hue = ((h % 360) + 360) % 360
  const saturation = clamp(s, 0, 1)
  const lightness = clamp(l, 0, 1)
  const c = (1 - Math.abs(2 * lightness - 1)) * saturation
  const x = c * (1 - Math.abs(((hue / 60) % 2) - 1))
  const m = lightness - c / 2

  let red: number
  let green: number
  let blue: number
  if (hue < 60) {
    red = c
    green = x
    blue = 0
  } else if (hue < 120) {
    red = x
    green = c
    blue = 0
  } else if (hue < 180) {
    red = 0
    green = c
    blue = x
  } else if (hue < 240) {
    red = 0
    green = x
    blue = c
  } else if (hue < 300) {
    red = x
    green = 0
    blue = c
  } else {
    red = c
    green = 0
    blue = x
  }

  return {
    r: Math.round((red + m) * 255),
    g: Math.round((green + m) * 255),
    b: Math.round((blue + m) * 255),
  }
}

export function rgbToHex(rgb: Rgb): string {
  const channel = (value: number): string =>
    clamp(Math.round(value), 0, 255).toString(16).padStart(2, '0')
  return `#${channel(rgb.r)}${channel(rgb.g)}${channel(rgb.b)}`
}

function hsl(h: number, s: number, l: number): string {
  return `hsl(${Math.round(((h % 360) + 360) % 360)} ${Math.round(s * 100)}% ${Math.round(l * 100)}%)`
}

function rgba(rgb: Rgb, alpha: number): string {
  return `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${alpha})`
}

function hslStringToRgb(value: Hsl): Rgb {
  return hslToRgb(value)
}

/** Stable hue for a song id, used when the artwork is missing or greyscale. */
export function hashHue(seed: string): number {
  let hash = 2166136261
  for (let index = 0; index < seed.length; index += 1) {
    hash ^= seed.charCodeAt(index)
    hash = Math.imul(hash, 16777619)
  }
  return Math.abs(hash) % 360
}

export function buildPalette(primaryHue: number, secondaryHue = primaryHue + 150): ThemePalette {
  const hue = ((primaryHue % 360) + 360) % 360
  const secondHue = ((secondaryHue % 360) + 360) % 360
  const accentHsl: Hsl = { h: hue, s: 0.68, l: 0.64 }
  const accent2Hsl: Hsl = { h: secondHue, s: 0.72, l: 0.6 }
  const deepHsl: Hsl = { h: hue, s: 0.78, l: 0.38 }
  const strongHsl: Hsl = { h: hue, s: 0.84, l: 0.82 }

  const accentRgb = hslStringToRgb(accentHsl)
  const accent2Rgb = hslStringToRgb(accent2Hsl)
  const deepRgb = hslStringToRgb(deepHsl)
  const strongRgb = hslStringToRgb(strongHsl)

  return {
    accent: rgbToHex(accentRgb),
    accentRgb: `${accentRgb.r}, ${accentRgb.g}, ${accentRgb.b}`,
    accentStrong: rgbToHex(strongRgb),
    accentStrongRgb: `${strongRgb.r}, ${strongRgb.g}, ${strongRgb.b}`,
    accent2: rgbToHex(accent2Rgb),
    accent2Rgb: `${accent2Rgb.r}, ${accent2Rgb.g}, ${accent2Rgb.b}`,
    accentDeep: rgbToHex(deepRgb),
    accentDeepRgb: `${deepRgb.r}, ${deepRgb.g}, ${deepRgb.b}`,
    accentSoft: rgba(accentRgb, 0.15),
    accentFaint: rgba(accentRgb, 0.06),
    bg: hsl(hue, 0.28, 0.045),
    bgSoft: hsl(hue, 0.24, 0.08),
    panel: `hsl(${Math.round(hue)} 22% 11% / 0.8)`,
    panelStrong: hsl(hue, 0.2, 0.13),
    panelRaised: hsl(hue, 0.19, 0.17),
    glow: rgba(accentRgb, 0.36),
    primaryHue: hue,
  }
}

export function fallbackPalette(seed = 'musicify'): ThemePalette {
  return buildPalette(hashHue(seed))
}

function hueDistance(a: number, b: number): number {
  const distance = Math.abs(a - b) % 360
  return distance > 180 ? 360 - distance : distance
}

/**
 * Pick the two most prominent saturated hues from RGBA pixels. The pixel
 * buffer is expected to come from a small (≈56 px) canvas, not the full poster.
 */
export function extractPalette(
  pixels: Uint8ClampedArray | number[],
  fallbackHue = 265,
): ThemePalette {
  const weights = new Float64Array(HUE_BUCKETS)
  let totalWeight = 0
  let averageR = 0
  let averageG = 0
  let averageB = 0
  let averageWeight = 0

  for (let index = 0; index + 3 < pixels.length; index += 4) {
    const r = pixels[index] ?? 0
    const g = pixels[index + 1] ?? 0
    const b = pixels[index + 2] ?? 0
    const alpha = (pixels[index + 3] ?? 255) / 255
    if (alpha < 0.2) continue

    averageR += r * alpha
    averageG += g * alpha
    averageB += b * alpha
    averageWeight += alpha

    const { h, s, l } = rgbToHsl({ r, g, b })
    if (s < 0.13 || l < 0.09 || l > 0.93) continue

    const weight = s * (1 - Math.abs(l - 0.55)) * alpha
    const bucket = Math.min(HUE_BUCKETS - 1, Math.floor(h / BUCKET_SIZE))
    weights[bucket] = (weights[bucket] ?? 0) + weight
    weights[(bucket + 1) % HUE_BUCKETS] = (weights[(bucket + 1) % HUE_BUCKETS] ?? 0) + weight * 0.35
    weights[(bucket + HUE_BUCKETS - 1) % HUE_BUCKETS] =
      (weights[(bucket + HUE_BUCKETS - 1) % HUE_BUCKETS] ?? 0) + weight * 0.35
    totalWeight += weight
  }

  let primaryBucket = -1
  let primaryWeight = 0
  for (let bucket = 0; bucket < HUE_BUCKETS; bucket += 1) {
    const weight = weights[bucket] ?? 0
    if (weight > primaryWeight) {
      primaryWeight = weight
      primaryBucket = bucket
    }
  }

  let primaryHue = fallbackHue
  if (primaryBucket >= 0 && totalWeight > 0.25) {
    primaryHue = (primaryBucket + 0.5) * BUCKET_SIZE
  } else if (averageWeight > 0) {
    const averageHue = rgbToHsl({
      r: averageR / averageWeight,
      g: averageG / averageWeight,
      b: averageB / averageWeight,
    })
    primaryHue = averageHue.s > 0.1 ? averageHue.h : fallbackHue
  }

  let secondaryBucket = -1
  let secondaryWeight = 0
  for (let bucket = 0; bucket < HUE_BUCKETS; bucket += 1) {
    const weight = weights[bucket] ?? 0
    const hue = (bucket + 0.5) * BUCKET_SIZE
    if (hueDistance(hue, primaryHue) < 55) continue
    if (weight > secondaryWeight) {
      secondaryWeight = weight
      secondaryBucket = bucket
    }
  }

  const secondaryHue =
    secondaryBucket >= 0 && secondaryWeight > 0.2
      ? (secondaryBucket + 0.5) * BUCKET_SIZE
      : primaryHue + 150

  return buildPalette(primaryHue, secondaryHue)
}

export function themeToCssVars(palette: ThemePalette): Record<string, string> {
  // The brand artwork is a blue-neon PNG. Rotating its hue by the difference
  // between the poster accent and the artwork's own blue keeps the logo in the
  // same colour family as the rest of the page without a second asset.
  const logoBaseHue = 220
  const logoHueRotate = ((palette.primaryHue - logoBaseHue + 540) % 360) - 180

  return {
    '--accent': palette.accent,
    '--accent-rgb': palette.accentRgb,
    '--accent-strong': palette.accentStrong,
    '--accent-strong-rgb': palette.accentStrongRgb,
    '--accent-2': palette.accent2,
    '--accent-2-rgb': palette.accent2Rgb,
    '--accent-deep': palette.accentDeep,
    '--accent-deep-rgb': palette.accentDeepRgb,
    '--accent-soft': palette.accentSoft,
    '--accent-faint': palette.accentFaint,
    '--logo-hue-rotate': `${Math.round(logoHueRotate)}deg`,
    '--bg': palette.bg,
    '--bg-soft': palette.bgSoft,
    '--panel': palette.panel,
    '--panel-strong': palette.panelStrong,
    '--panel-raised': palette.panelRaised,
    '--poster-glow': palette.glow,
  }
}
