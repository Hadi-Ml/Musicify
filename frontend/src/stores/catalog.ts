import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { getHomeFeed, listTracks, type ApiCardTrack, type ApiHomeFeed } from '@/api/client'

export type CatalogStatus = 'idle' | 'loading' | 'ready' | 'error'
export type SearchStatus = 'idle' | 'loading' | 'ready' | 'error'

const SEARCH_PAGE_SIZE = 48

/**
 * Public discovery state.
 *
 * The home page never requests the whole catalogue. It renders the small,
 * server-cached discovery feed and switches to a paged search endpoint only
 * when the visitor types or opens a genre.
 */
export const useCatalogStore = defineStore('catalog', () => {
  const feed = ref<ApiHomeFeed | null>(null)
  const status = ref<CatalogStatus>('idle')
  const error = ref<string | null>(null)

  const query = ref('')
  const activeGenre = ref('')
  const results = ref<ApiCardTrack[]>([])
  const resultCount = ref(0)
  const searchStatus = ref<SearchStatus>('idle')
  const searchError = ref<string | null>(null)

  let searchSequence = 0

  const newReleases = computed(() => feed.value?.newReleases ?? [])
  const popular = computed(() => feed.value?.popular ?? [])
  const genres = computed(() => feed.value?.genres ?? [])
  const artists = computed(() => feed.value?.artists ?? [])
  const stats = computed(() => feed.value?.stats ?? { tracks: 0, artists: 0, genres: 0 })
  const isBrowsing = computed(() => !query.value.trim() && !activeGenre.value)

  async function load(force = false): Promise<void> {
    if (status.value === 'loading') return
    if (status.value === 'ready' && !force) return
    status.value = 'loading'
    error.value = null
    try {
      feed.value = await getHomeFeed()
      status.value = 'ready'
    } catch (cause) {
      status.value = 'error'
      error.value = cause instanceof Error ? cause.message : String(cause)
    }
  }

  async function search(): Promise<void> {
    const text = query.value.trim()
    const genre = activeGenre.value
    if (!text && !genre) {
      resetSearch()
      return
    }

    // Rapid typing can start several requests. Only the newest one may write
    // its response, so a slow early query cannot replace the latest results.
    const sequence = (searchSequence += 1)
    searchStatus.value = 'loading'
    searchError.value = null
    try {
      const page = await listTracks({
        scope: 'catalogue',
        q: text || undefined,
        genre: genre || undefined,
        page_size: SEARCH_PAGE_SIZE,
      })
      if (sequence !== searchSequence) return
      results.value = page.results
      resultCount.value = page.count
      searchStatus.value = 'ready'
    } catch (cause) {
      if (sequence !== searchSequence) return
      searchStatus.value = 'error'
      searchError.value = cause instanceof Error ? cause.message : String(cause)
    }
  }

  function resetSearch(): void {
    searchSequence += 1
    results.value = []
    resultCount.value = 0
    searchStatus.value = 'idle'
    searchError.value = null
  }

  function selectGenre(name: string): void {
    activeGenre.value = name
    query.value = ''
    void search()
  }

  function clearGenre(): void {
    activeGenre.value = ''
    if (query.value.trim()) void search()
    else resetSearch()
  }

  function clearFilters(): void {
    query.value = ''
    activeGenre.value = ''
    resetSearch()
  }

  return {
    feed,
    status,
    error,
    query,
    activeGenre,
    results,
    resultCount,
    searchStatus,
    searchError,
    newReleases,
    popular,
    genres,
    artists,
    stats,
    isBrowsing,
    load,
    search,
    resetSearch,
    selectGenre,
    clearGenre,
    clearFilters,
  }
})
