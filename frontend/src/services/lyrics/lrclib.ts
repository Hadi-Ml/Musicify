import type { LyricsCandidate, LyricsProvider, LyricsQuery } from '@/types/lyrics'
import { detectLyricsFormat, normalizeLrc, stripWordTags } from '@/utils/lyricsFormat'

const LRCLIB_BASE = 'https://lrclib.net/api'
const CACHE_PREFIX = 'musicify:lrclib:v1:'
const CACHE_TTL_MS = 7 * 24 * 60 * 60 * 1000

interface LrclibResponse {
  instrumental?: boolean
  syncedLyrics?: string | null
  plainLyrics?: string | null
}

function cacheKey(query: LyricsQuery): string {
  return `${CACHE_PREFIX}${query.artistName.toLowerCase()}::${query.trackName.toLowerCase()}`
}

function readCache(query: LyricsQuery): LyricsCandidate | null {
  try {
    const raw = window.localStorage.getItem(cacheKey(query))
    if (!raw) return null
    const parsed = JSON.parse(raw) as { savedAt?: number; candidate?: LyricsCandidate }
    if (!parsed.savedAt || Date.now() - parsed.savedAt > CACHE_TTL_MS) return null
    return parsed.candidate ?? null
  } catch {
    return null
  }
}

function writeCache(query: LyricsQuery, candidate: LyricsCandidate): void {
  try {
    window.localStorage.setItem(cacheKey(query), JSON.stringify({ savedAt: Date.now(), candidate }))
  } catch {
    // Non-fatal: the network request just runs again next time.
  }
}

export function clearLrclibCache(query: LyricsQuery): void {
  try {
    window.localStorage.removeItem(cacheKey(query))
  } catch {
    // Ignore storage failures.
  }
}

function candidateFrom(data: LrclibResponse): LyricsCandidate | null {
  if (data.instrumental) return null

  if (data.syncedLyrics?.trim()) {
    const normalized = normalizeLrc(data.syncedLyrics)
    let format = detectLyricsFormat(normalized)
    let content = normalized

    // Mixed word-tagged/line-tagged files are treated as line-level.
    if (format === 'lrc' && content.includes('<')) {
      content = stripWordTags(content)
      format = detectLyricsFormat(content)
    }

    return {
      content,
      format,
      provider: 'lrclib',
      providerLabel: 'LRCLIB',
    }
  }

  if (data.plainLyrics?.trim()) {
    return {
      content: data.plainLyrics.trim(),
      format: 'plain',
      provider: 'lrclib',
      providerLabel: 'LRCLIB',
    }
  }

  return null
}

export const lrclibProvider: LyricsProvider = {
  id: 'lrclib',
  label: 'LRCLIB',
  async fetch(query: LyricsQuery, signal: AbortSignal): Promise<LyricsCandidate[]> {
    const cached = readCache(query)
    if (cached) return [cached]

    const params = new URLSearchParams({
      track_name: query.trackName,
      artist_name: query.artistName,
    })
    if (query.albumName) params.set('album_name', query.albumName)
    if (query.durationSeconds) params.set('duration', String(Math.round(query.durationSeconds)))

    const response = await fetch(`${LRCLIB_BASE}/get?${params.toString()}`, {
      signal,
      headers: { Accept: 'application/json' },
    })

    if (response.status === 404) return []
    if (!response.ok) {
      throw new Error(`LRCLIB returned HTTP ${response.status}`)
    }

    const data = (await response.json()) as LrclibResponse
    const candidate = candidateFrom(data)
    if (candidate) writeCache(query, candidate)
    return candidate ? [candidate] : []
  },
}
