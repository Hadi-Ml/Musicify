/**
 * Minimal typings for `lyrica` (the package ships no .d.ts in 1.0.9).
 * Mirrors the documented public API and the fields used by the Phase 1 player.
 */
declare module 'lyrica' {
  export interface LyricaAnimations {
    type?: 'solid' | 'scroll'
    autoScroll?: boolean
    wheelScroll?: boolean
    touchScroll?: boolean
    changeOnclick?: boolean
    activeLineAlignment?: 'top' | 'center' | 'bottom'
    positionOffset?: number
  }

  export interface LyricaOptions {
    type?: 'sync' | 'render' | 'parse'
    audioElement?: HTMLAudioElement
    containerElement?: HTMLElement
    singleElementRender?: boolean
    isAdvanced?: boolean
    doAdvanced?: boolean
    offset?: number
    autoStart?: boolean
    animations?: LyricaAnimations
  }

  export interface LyricaData {
    /**
     * `string[]` for line-level lyrics, `string[][]` (words) when
     * `isAdvanced && doAdvanced` is enabled.
     */
    lines: string[] | string[][]
    /** Index into `times` for each line (advanced mode only). */
    linesCounts: number[]
    /** Milliseconds. In advanced mode this contains line starts and word times. */
    times: number[]
    metadata: Record<string, string>
  }

  export interface LyricaCurrent {
    0: string | string[]
    1: number
    2: number
  }

  export default class Lyrica {
    constructor(lyrics: string, options: LyricaOptions, callback?: () => void)
    start(): void
    pause(): void
    next(distance?: number): [string, number, number] | undefined
    previous(distance?: number): [string, number, number] | undefined
    last(): [string, number, number] | undefined
    goTo(place: {
      time?: string | number
      lyric?: string | [string, number]
      index?: number
    }): [string, number, number] | undefined
    getCurrent(): [string | string[], number, number] | undefined
    getData(): LyricaData
  }
}
