import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  addToLibrary as apiAddToLibrary,
  clearImports as apiClearImports,
  createImport,
  getImport,
  listImports,
  listTracks,
  removeFromLibrary as apiRemoveFromLibrary,
  updateTrackVisibility as apiUpdateTrackVisibility,
  uploadTrack,
  type ApiImportJob,
  type ApiTrack,
} from '@/api/client'

export type LibraryStatus = 'idle' | 'loading' | 'ready' | 'error'

const ACTIVE_IMPORT_STATUSES = new Set(['queued', 'running'])

export const useLibraryStore = defineStore('library', () => {
  const items = ref<ApiTrack[]>([])
  const status = ref<LibraryStatus>('idle')
  const error = ref<string | null>(null)
  const search = ref('')
  const searching = ref(false)
  let fetchSequence = 0

  const imports = ref<ApiImportJob[]>([])
  const importsLoading = ref(false)
  const importError = ref<string | null>(null)

  const inLibrary = computed(() => items.value.filter((track) => track.inLibrary))
  const hasActiveImport = computed(() =>
    imports.value.some((job) => ACTIVE_IMPORT_STATUSES.has(job.status)),
  )
  const hasFinishedImport = computed(() =>
    imports.value.some((job) => !ACTIVE_IMPORT_STATUSES.has(job.status)),
  )

  async function fetchTracks(options: { q?: string } = {}) {
    if (options.q !== undefined) search.value = options.q

    // Every keystroke can start a request. Keep only the newest response so a
    // slow earlier query cannot overwrite the results for what is now typed.
    const sequence = (fetchSequence += 1)
    const firstLoad = items.value.length === 0
    if (firstLoad) status.value = 'loading'
    searching.value = true
    error.value = null
    try {
      // The library page is deliberately personal: only rows the signed-in
      // listener saved are returned, never the shared public catalogue.
      const page = await listTracks({ scope: 'library', q: search.value })
      if (sequence !== fetchSequence) return
      items.value = page.results
      status.value = 'ready'
    } catch (cause) {
      if (sequence !== fetchSequence) return
      status.value = 'error'
      error.value = cause instanceof Error ? cause.message : String(cause)
    } finally {
      if (sequence === fetchSequence) searching.value = false
    }
  }

  async function upload(
    file: File,
    meta: { title?: string; artist?: string; album?: string; genre?: string; visibility?: string },
  ): Promise<ApiTrack> {
    const track = await uploadTrack(file, meta)
    const existing = items.value.findIndex((item) => item.id === track.id)
    if (existing >= 0) items.value.splice(existing, 1, track)
    else items.value.unshift(track)
    return track
  }

  async function addToLibrary(trackId: string): Promise<void> {
    const track = await apiAddToLibrary(trackId)
    const index = items.value.findIndex((item) => item.id === track.id)
    if (index >= 0) items.value.splice(index, 1, track)
  }

  async function removeFromLibrary(trackId: string): Promise<void> {
    await apiRemoveFromLibrary(trackId)
    const track = items.value.find((item) => item.id === trackId)
    if (track) track.inLibrary = false
  }

  async function setVisibility(
    trackId: string,
    visibility: 'public' | 'unlisted' | 'private',
  ): Promise<ApiTrack> {
    const track = await apiUpdateTrackVisibility(trackId, visibility)
    const index = items.value.findIndex((item) => item.id === track.id)
    if (index >= 0) items.value.splice(index, 1, track)
    return track
  }

  async function clearFinishedImports(): Promise<number> {
    const { cleared } = await apiClearImports()
    imports.value = imports.value.filter((job) => ACTIVE_IMPORT_STATUSES.has(job.status))
    return cleared
  }

  async function loadImports(): Promise<void> {
    importsLoading.value = true
    importError.value = null
    try {
      imports.value = await listImports()
    } catch (cause) {
      importError.value = cause instanceof Error ? cause.message : String(cause)
    } finally {
      importsLoading.value = false
    }
  }

  async function startImport(spotifyUrl: string): Promise<ApiImportJob> {
    importError.value = null
    const job = await createImport(spotifyUrl)
    imports.value.unshift(job)
    return job
  }

  async function pollImport(jobId: string): Promise<ApiImportJob | null> {
    try {
      const job = await getImport(jobId)
      const index = imports.value.findIndex((item) => item.id === job.id)
      if (index >= 0) imports.value.splice(index, 1, job)
      else imports.value.unshift(job)
      if (!ACTIVE_IMPORT_STATUSES.has(job.status)) await fetchTracks()
      return job
    } catch {
      return null
    }
  }

  return {
    items,
    status,
    error,
    search,
    searching,
    imports,
    importsLoading,
    importError,
    inLibrary,
    hasActiveImport,
    hasFinishedImport,
    fetchTracks,
    upload,
    addToLibrary,
    removeFromLibrary,
    setVisibility,
    loadImports,
    clearFinishedImports,
    startImport,
    pollImport,
  }
})
