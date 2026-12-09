export type LyricFormat = 'enhanced-lrc' | 'lrc' | 'plain'

export interface LyricsCandidate {
  /** Normalized lyric text (LRC or plain text). */
  content: string
  format: LyricFormat
  /** Identifier of the provider that returned this candidate. */
  provider: string
  /** Human-readable provider label shown in the UI. */
  providerLabel: string
}

export interface ResolvedLyrics extends LyricsCandidate {
  /** True when word-level timings survived parsing/normalization. */
  wordTimed: boolean
  /** Populated when the provider explicitly reported an instrumental track. */
  instrumental?: boolean
}

export interface LyricsQuery {
  trackName: string
  artistName: string
  albumName?: string
  durationSeconds?: number
}

export interface LyricsProvider {
  id: string
  label: string
  fetch(query: LyricsQuery, signal: AbortSignal): Promise<LyricsCandidate[]>
}

export interface SongDefinition {
  id: string
  title: string
  artist: string
  album?: string
  durationSeconds: number
  /** File name relative to the media root (samples/ in Phase 1). */
  audioFile: string
  /** Optional cover-art path relative to the media root. */
  posterFile?: string
  lyricsSource: 'lrclib' | 'local-demo'
  /** Metadata used to query lyric providers. */
  lrclib?: LyricsQuery
}

export interface ResolvedSong extends SongDefinition {
  audioUrl: string
  posterUrl: string | null
  lyrics: ResolvedLyrics | null
  lyricsError: string | null
}
