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
  /** Canonical catalogue lyrics or this account's private overlay. */
  source?: 'canonical' | 'user'
}

export interface ResolvedSong {
  id: string
  title: string
  artist: string
  artists: string[]
  album?: string
  durationSeconds: number
  audioUrl: string
  posterUrl: string | null
  sourceType: string
  visibility: 'public' | 'unlisted' | 'private'
  inLibrary: boolean
  lyrics: ResolvedLyrics | null
  lyricsError: string | null
  /** Canonical lyrics belong to the catalogue; user lyrics are this account's overlay. */
  lyricsSource: 'canonical' | 'user' | null
  lyricsEtag: string | null
  canEditLyrics: boolean
  canShare: boolean
}
