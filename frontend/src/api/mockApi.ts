import demoLrc from '../../../samples/demo/word-sync.lrc?raw'

import { findSongDefinition } from '@/data/songs'
import { clearLrclibCache } from '@/services/lyrics/lrclib'
import { resolveLyrics } from '@/services/lyrics'
import type { ResolvedSong } from '@/types/lyrics'
import { detectLyricsFormat, normalizeLrc } from '@/utils/lyricsFormat'

/**
 * Mock API layer. It mimics the shape the Django backend will eventually
 * expose: song metadata + a configurable audio URL + resolved lyrics.
 */
function mediaUrl(file: string): string {
  const base = (import.meta.env.VITE_MEDIA_BASE_URL ?? '').replace(/\/+$/, '')
  const encoded = file.split('/').map(encodeURIComponent).join('/')
  return `${base}/${encoded}`
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

export function clearSongLyricsCache(songId: string): void {
  const definition = findSongDefinition(songId)
  if (definition?.lrclib) clearLrclibCache(definition.lrclib)
}

export async function loadSong(songId: string): Promise<ResolvedSong | null> {
  const definition = findSongDefinition(songId)
  if (!definition) return null

  // Small artificial latency keeps loading states exercised like a real API.
  await delay(140)

  const audioUrl = mediaUrl(definition.audioFile)
  const posterUrl = definition.posterFile ? mediaUrl(definition.posterFile) : null

  if (definition.lyricsSource === 'local-demo') {
    const content = normalizeLrc(demoLrc)
    const format = detectLyricsFormat(content)
    return {
      ...definition,
      audioUrl,
      posterUrl,
      lyrics: {
        content,
        format,
        provider: 'local-demo',
        providerLabel: 'Local demo',
        wordTimed: format === 'enhanced-lrc',
      },
      lyricsError: null,
    }
  }

  if (!definition.lrclib) {
    return {
      ...definition,
      audioUrl,
      posterUrl,
      lyrics: null,
      lyricsError: 'No lyric provider configured for this song.',
    }
  }

  const { lyrics, error } = await resolveLyrics(definition.lrclib)
  return { ...definition, audioUrl, posterUrl, lyrics, lyricsError: error }
}
