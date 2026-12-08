import type { LyricsCandidate, LyricsProvider, LyricsQuery, ResolvedLyrics } from '@/types/lyrics'
import { pickBestLyrics } from '@/utils/lyricsFormat'

import { lrclibProvider } from './lrclib'

/**
 * Phase 1 provider chain.
 *
 * Only public, CORS-enabled, LRC-producing providers are wired up here.
 * Unison / Better Lyrics / LyricsPlus are deliberately deferred: they return
 * word-synced TTML (which neither Lyrica nor lrc-audio-player parses) and need
 * attribution, API keys or dead/paid upstreams. The interface is ready for
 * them when a TTML decision is made.
 */
const providers: LyricsProvider[] = [lrclibProvider]

export interface ResolveLyricsResult {
  lyrics: ResolvedLyrics | null
  error: string | null
}

function withWordTiming(candidate: LyricsCandidate): ResolvedLyrics {
  return {
    ...candidate,
    wordTimed: candidate.format === 'enhanced-lrc',
  }
}

export async function resolveLyrics(
  query: LyricsQuery,
  options: { signal?: AbortSignal; timeoutMs?: number } = {},
): Promise<ResolveLyricsResult> {
  const timeoutMs = options.timeoutMs ?? 6000
  const timeout = AbortSignal.timeout(timeoutMs)
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout

  const collected: LyricsCandidate[] = []
  const failures: string[] = []

  for (const provider of providers) {
    try {
      collected.push(...(await provider.fetch(query, signal)))
    } catch (error) {
      if (signal.aborted) break
      failures.push(error instanceof Error ? error.message : String(error))
    }
  }

  const best = pickBestLyrics(collected)
  if (best) return { lyrics: withWordTiming(best), error: null }

  if (signal.aborted) {
    return { lyrics: null, error: 'Lyric lookup timed out. Check your connection and retry.' }
  }

  return {
    lyrics: null,
    error:
      failures.length > 0
        ? `Could not load lyrics: ${failures.join('; ')}`
        : 'No synced or plain lyrics were found for this track.',
  }
}
