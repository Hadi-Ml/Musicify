/**
 * Typed client for the Django API.
 *
 * Access and refresh tokens live in localStorage so a browser reload keeps the
 * session. Media URLs (<audio>/<img>) cannot send an Authorization header, so
 * the same access token is appended as ``?token=`` only for API media paths.
 */

export interface ApiUser {
  id: string
  email: string
  display_name: string
  role: string
  status: string
  email_verified: boolean
  upload_quota_mb: number | null
  last_login_at: string | null
  created_at: string
}

export interface ApiLyrics {
  content: string
  format: 'enhanced-lrc' | 'lrc' | 'plain'
  provider: string
  providerLabel: string
  wordTimed: boolean
  source: 'canonical' | 'user'
  version: number | null
  updatedAt: string | null
}

export interface ApiTrack {
  id: string
  slug: string | null
  title: string
  artist: string
  artists: string[]
  album: string
  genre: string
  genres?: string[]
  durationSeconds: number
  audioUrl: string | null
  posterUrl: string | null
  sourceType: string
  visibility: 'public' | 'unlisted' | 'private'
  inLibrary: boolean
  canEditVisibility?: boolean
  canShare?: boolean
  lyricsStatus: 'ready' | 'missing'
  lyrics?: ApiLyrics | null
  lyricsSource?: 'canonical' | 'user' | null
  lyricsVersion?: number | null
  lyricsEtag?: string | null
  canEditLyrics?: boolean
}

/** The minimal track shape a card or the player queue needs. */
export interface ApiCardTrack {
  id: string
  title: string
  artist: string
  album: string
  genre: string
  genres?: string[]
  durationSeconds: number
  posterUrl: string | null
  inLibrary?: boolean
}

/** A card-sized track from the public discovery feed. */
export interface ApiHomeTrack extends ApiCardTrack {
  slug: string | null
  artists: string[]
  audioUrl: string | null
  libraryCount: number
  created_at: string
}

export interface ApiHomeGenre {
  name: string
  trackCount: number
  posterUrl: string | null
  sampleTrackId: string | null
}

export interface ApiHomeArtist {
  id: string
  name: string
  trackCount: number
  posterUrl: string | null
  sampleTrackId: string | null
}

export interface ApiHomeFeed {
  generatedAt: string
  newReleases: ApiHomeTrack[]
  popular: ApiHomeTrack[]
  genres: ApiHomeGenre[]
  artists: ApiHomeArtist[]
  stats: { tracks: number; artists: number; genres: number }
}

export interface ApiImportJob {
  id: string
  spotify_url: string
  status: string
  total: number
  landed: number
  skipped: number
  failed: number
  processed: number
  progress: number
  failed_titles: string[]
  error_code: string
  error_message: string
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface ApiShareLink {
  token: string
  path: string
  created_at: string
  expires_at: string | null
}

export interface ApiSharedTrack extends ApiTrack {
  share: { token: string; expiresAt: string | null }
}

interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

const ACCESS_KEY = 'musicify:access'
const REFRESH_KEY = 'musicify:refresh'

const configuredBase = (import.meta.env.VITE_API_BASE_URL || '').trim()

export const apiBase = (configuredBase || '/api').replace(/\/+$/, '')

export class ApiError extends Error {
  status: number
  code: string
  data: unknown

  constructor(message: string, status: number, code = 'request_failed', data?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.data = data
  }
}

export function getAccessToken(): string | null {
  try {
    return window.localStorage.getItem(ACCESS_KEY)
  } catch {
    return null
  }
}

export function getRefreshToken(): string | null {
  try {
    return window.localStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}

export function setTokens(access: string, refresh?: string | null): void {
  try {
    window.localStorage.setItem(ACCESS_KEY, access)
    if (refresh) window.localStorage.setItem(REFRESH_KEY, refresh)
  } catch {
    // Private mode: the in-memory request still works for this page.
  }
}

export function clearTokens(): void {
  try {
    window.localStorage.removeItem(ACCESS_KEY)
    window.localStorage.removeItem(REFRESH_KEY)
  } catch {
    // Ignore storage failures.
  }
}

function unwrapDetail(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== 'object') return fallback
  const record = payload as Record<string, unknown>
  if (typeof record.detail === 'string') return record.detail
  for (const value of Object.values(record)) {
    if (typeof value === 'string') return value
    if (Array.isArray(value) && typeof value[0] === 'string') return value[0]
  }
  return fallback
}

function errorCode(payload: unknown): string {
  if (payload && typeof payload === 'object') {
    const code = (payload as Record<string, unknown>).code
    if (typeof code === 'string') return code
  }
  return 'request_failed'
}

let refreshInFlight: Promise<boolean> | null = null

async function refreshAccessToken(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight
  const refresh = getRefreshToken()
  if (!refresh) return false

  refreshInFlight = (async () => {
    try {
      const response = await fetch(`${apiBase}/auth/token/refresh/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh }),
      })
      if (!response.ok) {
        clearTokens()
        return false
      }
      const data = (await response.json()) as { access?: string; refresh?: string }
      if (!data.access) {
        clearTokens()
        return false
      }
      setTokens(data.access, data.refresh ?? refresh)
      return true
    } catch {
      clearTokens()
      return false
    } finally {
      refreshInFlight = null
    }
  })()

  return refreshInFlight
}

interface RequestOptions {
  method?: string
  body?: unknown
  auth?: boolean
  headers?: Record<string, string>
  retry?: boolean
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { ...(options.headers ?? {}) }
  let body: BodyInit | undefined

  if (options.body instanceof FormData) {
    body = options.body
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }

  const token = getAccessToken()
  if (token && options.auth !== false) headers.Authorization = `Bearer ${token}`

  let response: Response
  try {
    response = await fetch(`${apiBase}${path}`, {
      method: options.method ?? 'GET',
      headers,
      body,
    })
  } catch (cause) {
    throw new ApiError(
      cause instanceof Error ? cause.message : 'Network request failed.',
      0,
      'network_error',
    )
  }

  if (response.status === 401 && token && !options.retry) {
    const refreshed = await refreshAccessToken()
    if (refreshed) return request<T>(path, { ...options, retry: true })
  }

  if (response.status === 204) return undefined as T

  const text = await response.text()
  let payload: unknown = null
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      payload = text
    }
  }

  if (!response.ok) {
    throw new ApiError(
      unwrapDetail(payload, response.statusText || 'Request failed.'),
      response.status,
      errorCode(payload),
      payload,
    )
  }

  return payload as T
}

// --- Auth -----------------------------------------------------------------

export async function login(email: string, password: string) {
  const data = await request<{ access: string; refresh: string; user: ApiUser }>('/auth/login/', {
    method: 'POST',
    body: { email, password },
    auth: false,
  })
  setTokens(data.access, data.refresh)
  return data.user
}

export async function register(input: {
  email: string
  display_name: string
  password1: string
  password2: string
}): Promise<{ user: ApiUser | null; verificationRequired: boolean }> {
  const data = await request<{ access?: string; refresh?: string; user?: ApiUser }>(
    '/auth/registration/',
    { method: 'POST', body: input, auth: false },
  )
  if (data.access) {
    setTokens(data.access, data.refresh ?? null)
    return { user: data.user ?? (await getCurrentUser()), verificationRequired: false }
  }
  // Production requires e-mail verification before login is possible, so no
  // session can be started yet.
  return { user: null, verificationRequired: true }
}

export async function googleLogin(idToken: string): Promise<ApiUser> {
  const data = await request<{ access: string; refresh: string; user?: ApiUser }>('/auth/google/', {
    method: 'POST',
    body: { id_token: idToken },
    auth: false,
  })
  setTokens(data.access, data.refresh)
  return data.user ?? (await getCurrentUser())
}

export async function githubLogin(code: string): Promise<ApiUser> {
  const data = await request<{ access: string; refresh: string; user?: ApiUser }>('/auth/github/', {
    method: 'POST',
    body: { code },
    auth: false,
  })
  setTokens(data.access, data.refresh)
  return data.user ?? (await getCurrentUser())
}

export function updateProfile(displayName: string): Promise<ApiUser> {
  return request<ApiUser>('/auth/user/', {
    method: 'PATCH',
    body: { display_name: displayName },
  })
}

export function changePassword(input: {
  oldPassword: string
  newPassword1: string
  newPassword2: string
}): Promise<{ detail?: string }> {
  return request<{ detail?: string }>('/auth/password/change/', {
    method: 'POST',
    body: {
      old_password: input.oldPassword,
      new_password1: input.newPassword1,
      new_password2: input.newPassword2,
    },
  })
}

export function getCurrentUser(): Promise<ApiUser> {
  return request<ApiUser>('/auth/user/')
}

export async function logout(): Promise<void> {
  const refresh = getRefreshToken()
  try {
    if (refresh) {
      await request('/auth/logout/', { method: 'POST', body: { refresh } })
    }
  } finally {
    clearTokens()
  }
}

// --- Catalogue / library ---------------------------------------------------

export function getHomeFeed(): Promise<ApiHomeFeed> {
  return request<ApiHomeFeed>('/home/', { auth: false })
}

export async function listTracks(
  params: { scope?: string; q?: string; genre?: string; page_size?: number } = {},
) {
  const query = new URLSearchParams()
  if (params.scope) query.set('scope', params.scope)
  if (params.q) query.set('q', params.q)
  if (params.genre) query.set('genre', params.genre)
  if (params.page_size) query.set('page_size', String(params.page_size))
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return request<Paginated<ApiTrack>>(`/songs/${suffix}`)
}

export function getTrack(id: string): Promise<ApiTrack> {
  return request<ApiTrack>(`/songs/${id}/`)
}

export function addToLibrary(id: string): Promise<ApiTrack> {
  return request<ApiTrack>(`/songs/${id}/`, { method: 'POST' })
}

export function removeFromLibrary(id: string): Promise<void> {
  return request<void>(`/songs/${id}/`, { method: 'DELETE' })
}

export function updateTrackVisibility(
  id: string,
  visibility: 'public' | 'unlisted' | 'private',
): Promise<ApiTrack> {
  return request<ApiTrack>(`/songs/${id}/`, {
    method: 'PATCH',
    body: { visibility },
  })
}

// --- Read-only share links ------------------------------------------------

export function getShareLink(id: string): Promise<{ share: ApiShareLink | null }> {
  return request<{ share: ApiShareLink | null }>(`/songs/${id}/share/`)
}

export function createShareLink(id: string): Promise<{ share: ApiShareLink }> {
  return request<{ share: ApiShareLink }>(`/songs/${id}/share/`, { method: 'POST' })
}

export function revokeShareLink(id: string): Promise<{ revoked: number }> {
  return request<{ revoked: number }>(`/songs/${id}/share/`, { method: 'DELETE' })
}

export function getSharedTrack(token: string): Promise<ApiSharedTrack> {
  // Share links are public; never send a stale session token with them.
  return request<ApiSharedTrack>(`/share/${token}/`, { auth: false })
}

export function uploadSharePoster(token: string, poster: Blob): Promise<{ poster: string }> {
  const form = new FormData()
  form.append('poster', poster, 'poster.png')
  return request<{ poster: string }>(`/share/${token}/poster.png`, {
    method: 'POST',
    body: form,
  })
}

export function uploadTrack(
  file: File,
  meta: {
    title?: string
    artist?: string
    album?: string
    genre?: string
    visibility?: string
  },
): Promise<ApiTrack> {
  const form = new FormData()
  form.append('file', file)
  for (const [key, value] of Object.entries(meta)) {
    if (value) form.append(key, value)
  }
  return request<ApiTrack>('/songs/', { method: 'POST', body: form })
}

// --- Lyrics ---------------------------------------------------------------

export interface LyricsResponse {
  lyrics: ApiLyrics | null
  source: 'canonical' | 'user' | null
  etag: string | null
}

export function getTrackLyrics(id: string): Promise<LyricsResponse> {
  return request<LyricsResponse>(`/songs/${id}/lyrics/`)
}

export function saveTrackLyrics(
  id: string,
  content: string,
  etag: string | null,
  origin: 'edited' | 'uploaded' = 'edited',
): Promise<LyricsResponse> {
  return request<LyricsResponse>(`/songs/${id}/lyrics/`, {
    method: 'PUT',
    body: { content, origin },
    headers: etag ? { 'If-Match': etag } : {},
  })
}

export function uploadTrackLyrics(id: string, file: File): Promise<LyricsResponse> {
  const form = new FormData()
  form.append('file', file)
  return request<LyricsResponse>(`/songs/${id}/lyrics/upload/`, {
    method: 'POST',
    body: form,
  })
}

export function deleteTrackLyrics(id: string): Promise<LyricsResponse> {
  return request<LyricsResponse>(`/songs/${id}/lyrics/`, { method: 'DELETE' })
}

export function refreshTrackLyrics(id: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/songs/${id}/lyrics/refresh/`, { method: 'POST' })
}

// --- Spotify imports ------------------------------------------------------

export function listImports(): Promise<ApiImportJob[]> {
  return request<ApiImportJob[]>('/imports/')
}

export function createImport(spotifyUrl: string): Promise<ApiImportJob> {
  return request<ApiImportJob>('/imports/', {
    method: 'POST',
    body: { spotify_url: spotifyUrl },
  })
}

export function getImport(id: string): Promise<ApiImportJob> {
  return request<ApiImportJob>(`/imports/${id}/`)
}

/** Remove every finished or failed import from the caller's history. */
export function clearImports(): Promise<{ cleared: number }> {
  return request<{ cleared: number }>('/imports/', { method: 'DELETE' })
}

// --- Media ----------------------------------------------------------------

function isApiMedia(url: string): boolean {
  return url.includes('/api/audio/') || url.includes('/api/artwork/') || url.includes('/api/songs/')
}

/** Append the access token where a browser element cannot send headers. */
export function withMediaToken(url: string | null): string | null {
  if (!url) return null
  const token = getAccessToken()
  if (!token || !isApiMedia(url)) return url
  try {
    const parsed = new URL(url, window.location.origin)
    parsed.searchParams.set('token', token)
    return parsed.toString()
  } catch {
    return url
  }
}

export type DownloadFormat = 'mp3' | 'lrc'

export interface DownloadOptions {
  /** ``mine`` downloads the caller's lyric overlay; share links always use canonical. */
  lyrics?: 'mine' | 'canonical'
  format?: DownloadFormat
  /** Public share token for read-only downloads without an account. */
  share?: string
}

export function downloadUrl(id: string, options: DownloadOptions = {}): string {
  const params = new URLSearchParams()
  params.set('lyrics', options.lyrics ?? 'mine')
  params.set('kind', options.format ?? 'mp3')
  if (options.share) params.set('share', options.share)
  const path = `${apiBase}/songs/${id}/download/?${params.toString()}`
  return withMediaToken(path) ?? path
}
