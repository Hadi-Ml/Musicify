import type { QueueTrack, RepeatMode } from '@/types/player'

const STORAGE_KEY = 'musicify:player:v1'

export interface StoredPlayerState {
  queue: QueueTrack[]
  currentId: string | null
  queueIndex: number
  volume: number
  muted: boolean
  shuffle: boolean
  repeat: RepeatMode
}

function getStorage(): Storage | null {
  try {
    return window.localStorage
  } catch {
    // Private mode or a non-browser test environment.
    return null
  }
}

function isQueueTrack(value: unknown): value is QueueTrack {
  if (!value || typeof value !== 'object') return false
  const entry = value as Record<string, unknown>
  return (
    typeof entry.id === 'string' &&
    typeof entry.title === 'string' &&
    typeof entry.artist === 'string' &&
    typeof entry.durationSeconds === 'number' &&
    (entry.posterUrl === null || typeof entry.posterUrl === 'string')
  )
}

function isRepeatMode(value: unknown): value is RepeatMode {
  return value === 'off' || value === 'all' || value === 'one'
}

/** Read the last queue/volume snapshot; corrupted payloads are discarded. */
export function loadPlayerState(): StoredPlayerState | null {
  const storage = getStorage()
  if (!storage) return null
  try {
    const raw = storage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object') return null
    const data = parsed as Record<string, unknown>
    if (!Array.isArray(data.queue) || !data.queue.every(isQueueTrack)) return null
    return {
      queue: data.queue,
      currentId: typeof data.currentId === 'string' ? data.currentId : null,
      queueIndex: typeof data.queueIndex === 'number' ? data.queueIndex : -1,
      volume: typeof data.volume === 'number' ? Math.min(1, Math.max(0, data.volume)) : 1,
      muted: data.muted === true,
      shuffle: data.shuffle === true,
      repeat: isRepeatMode(data.repeat) ? data.repeat : 'off',
    }
  } catch {
    return null
  }
}

export function savePlayerState(state: StoredPlayerState): void {
  const storage = getStorage()
  if (!storage) return
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(state))
  } catch {
    // Quota errors must never break playback.
  }
}

export function clearPlayerState(): void {
  const storage = getStorage()
  if (!storage) return
  try {
    storage.removeItem(STORAGE_KEY)
  } catch {
    // Ignore storage failures.
  }
}
