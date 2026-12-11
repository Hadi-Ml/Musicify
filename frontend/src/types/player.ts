/** Shared types for the persistent player. */
export interface QueueTrack {
  id: string
  title: string
  artist: string
  album?: string
  posterUrl: string | null
  durationSeconds: number
}

export type RepeatMode = 'off' | 'all' | 'one'
