import { describe, expect, it } from 'vitest'

import {
  buildPalette,
  extractPalette,
  fallbackPalette,
  hashHue,
  hslToRgb,
  rgbToHex,
  rgbToHsl,
  themeToCssVars,
} from './palette'

function pixels(colors: Array<[number, number, number]>): Uint8ClampedArray {
  const buffer = new Uint8ClampedArray(colors.length * 4)
  colors.forEach(([r, g, b], index) => {
    buffer[index * 4] = r
    buffer[index * 4 + 1] = g
    buffer[index * 4 + 2] = b
    buffer[index * 4 + 3] = 255
  })
  return buffer
}

describe('colour conversion', () => {
  it('round-trips primary colours through HSL', () => {
    expect(rgbToHex(hslToRgb({ h: 0, s: 1, l: 0.5 }))).toBe('#ff0000')
    expect(rgbToHex(hslToRgb({ h: 120, s: 1, l: 0.5 }))).toBe('#00ff00')
    expect(rgbToHex(hslToRgb({ h: 240, s: 1, l: 0.5 }))).toBe('#0000ff')
  })

  it('reports a sensible hue for a known colour', () => {
    const hsl = rgbToHsl({ r: 255, g: 0, b: 0 })
    expect(hsl.h).toBeCloseTo(0, 4)
    expect(hsl.s).toBeCloseTo(1, 4)
    expect(hsl.l).toBeCloseTo(0.5, 4)
  })
})

describe('hashHue', () => {
  it('is stable and within the hue circle', () => {
    const first = hashHue('wonderland')
    expect(hashHue('wonderland')).toBe(first)
    expect(first).toBeGreaterThanOrEqual(0)
    expect(first).toBeLessThan(360)
  })
})

describe('extractPalette', () => {
  it('samples a saturated poster hue', () => {
    const palette = extractPalette(pixels(Array.from({ length: 64 }, () => [40, 90, 230])), 265)
    expect(palette.primaryHue).toBeGreaterThan(210)
    expect(palette.primaryHue).toBeLessThan(250)
    expect(palette.accent).toMatch(/^#[0-9a-f]{6}$/)
    expect(palette.accentRgb).toMatch(/^\d+, \d+, \d+$/)
  })

  it('falls back to the supplied hue for a greyscale image', () => {
    const palette = extractPalette(pixels(Array.from({ length: 64 }, () => [80, 80, 80])), 200)
    expect(palette.primaryHue).toBe(200)
  })

  it('builds a complete, usable theme', () => {
    const palette = buildPalette(280, 120)
    const variables = themeToCssVars(palette)
    expect(Object.keys(variables)).toContain('--accent')
    expect(variables['--accent-rgb']).toContain(',')
    expect(variables['--bg']).toContain('hsl(')
    expect(fallbackPalette('demo').primaryHue).toBe(hashHue('demo'))
  })
})
