import type { SongDefinition } from '@/types/lyrics'

/**
 * Phase 1 catalogue. Audio lives in the local `samples/` directory and is
 * served by Vite only in dev; `VITE_MEDIA_BASE_URL` can point at a future
 * Django streaming endpoint without touching the player code.
 */
export const SONG_CATALOG: readonly SongDefinition[] = [
  {
    id: 'wonderland',
    title: 'WONDERLAND',
    artist: 'Neoni',
    durationSeconds: 197.333,
    audioFile: '1_1 - WONDERLAND - Neoni (320).mp3',
    posterFile: 'covers/wonderland.jpg',
    lyricsSource: 'lrclib',
    lrclib: { trackName: 'WONDERLAND', artistName: 'Neoni' },
  },
  {
    id: 'kingdom-of-cards',
    title: 'Kingdom Of Cards',
    artist: 'Bad Omens',
    durationSeconds: 261.6,
    audioFile: '1_1 - Kingdom Of Cards - Bad Omens (320).mp3',
    posterFile: 'covers/kingdom-of-cards.jpg',
    lyricsSource: 'lrclib',
    lrclib: { trackName: 'Kingdom Of Cards', artistName: 'Bad Omens' },
  },
  {
    id: 'said-done',
    title: 'Said & Done',
    artist: 'Bad Omens',
    durationSeconds: 204.867,
    audioFile: '1_8 - Said  Done - Bad Omens (320).mp3',
    posterFile: 'covers/said-done.jpg',
    lyricsSource: 'lrclib',
    lrclib: { trackName: 'Said & Done', artistName: 'Bad Omens' },
  },
  {
    id: 'demo-word-sync',
    title: 'Word Sync Demo',
    artist: 'Musicify Phase 1',
    album: 'License-clean generated demo',
    durationSeconds: 35.23,
    audioFile: 'demo/word-sync.mp3',
    posterFile: 'demo/cover.svg',
    lyricsSource: 'local-demo',
  },
]

export const DEFAULT_SONG_ID = 'wonderland'

export function findSongDefinition(songId: string): SongDefinition | undefined {
  return SONG_CATALOG.find((song) => song.id === songId)
}
