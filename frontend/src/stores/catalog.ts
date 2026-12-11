import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { listTracks, type ApiTrack } from '@/api/client'

export type CatalogStatus = 'idle' | 'loading' | 'ready' | 'error'

export const useCatalogStore = defineStore('catalog', () => {
  const items = ref<ApiTrack[]>([])
  const status = ref<CatalogStatus>('idle')
  const error = ref<string | null>(null)
  const query = ref('')
  const genre = ref('')

  const genres = computed(() => {
    const seen = new Set<string>()
    for (const track of items.value) {
      const name = track.genre.trim()
      if (name) seen.add(name)
    }
    return [...seen].sort((left, right) => left.localeCompare(right))
  })

  const filtered = computed(() => {
    const text = query.value.trim().toLowerCase()
    return items.value.filter((track) => {
      if (genre.value && track.genre.toLowerCase() !== genre.value.toLowerCase()) return false
      if (!text) return true
      return [track.title, track.artist, track.album, track.genre].some((value) =>
        value?.toLowerCase().includes(text),
      )
    })
  })

  async function load(force = false): Promise<void> {
    if (status.value === 'loading') return
    if (status.value === 'ready' && !force) return
    status.value = 'loading'
    error.value = null
    try {
      const page = await listTracks({ scope: 'catalogue', page_size: 200 })
      items.value = page.results
      status.value = 'ready'
    } catch (cause) {
      status.value = 'error'
      error.value = cause instanceof Error ? cause.message : String(cause)
    }
  }

  function resetFilters(): void {
    query.value = ''
    genre.value = ''
  }

  return { items, status, error, query, genre, genres, filtered, load, resetFilters }
})
