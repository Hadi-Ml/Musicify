<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import SongCard from '@/components/SongCard.vue'
import type { ApiTrack } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { useCatalogStore } from '@/stores/catalog'
import { usePlayerStore } from '@/stores/player'

const auth = useAuthStore()
const catalog = useCatalogStore()
const player = usePlayerStore()

const searchInput = ref<HTMLInputElement | null>(null)

const hasResults = computed(() => catalog.filtered.length > 0)
const categoryCount = computed(() => catalog.genres.length)

function isPlaying(track: ApiTrack): boolean {
  return player.song?.id === track.id && player.isPlaying
}

function onPlay(track: ApiTrack): void {
  if (player.song?.id === track.id) {
    void player.togglePlayback()
    return
  }
  void player.playTrack(track.id, catalog.filtered)
}

function onShortcut(event: KeyboardEvent): void {
  const target = event.target as HTMLElement | null
  const typing =
    target instanceof HTMLInputElement ||
    target instanceof HTMLTextAreaElement ||
    target instanceof HTMLSelectElement ||
    target?.isContentEditable
  if (event.key !== '/' || typing || event.metaKey || event.ctrlKey || event.altKey) return
  event.preventDefault()
  searchInput.value?.focus()
}

onMounted(() => {
  void catalog.load()
  window.addEventListener('keydown', onShortcut)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onShortcut)
})
</script>

<template>
  <section class="home-view">
    <header class="home-hero">
      <p class="track-header__eyebrow">Public catalogue</p>
      <h1 class="home-hero__title">Find your next lyric line.</h1>
      <p class="home-hero__lead">
        Browse songs the community has shared, filter by genre, and press play. The music keeps
        going while you explore the rest of Musicify.
      </p>
      <div class="home-hero__actions">
        <RouterLink v-if="auth.isAuthenticated" class="button button--primary" to="/library">
          Open your library
        </RouterLink>
        <RouterLink v-else class="button button--primary" to="/register">
          Create an account
        </RouterLink>
        <RouterLink v-if="!auth.isAuthenticated" class="button button--ghost" to="/login">
          Sign in
        </RouterLink>
        <RouterLink v-else class="button button--ghost" to="/profile">Your profile</RouterLink>
        <span class="home-hero__note" role="status">
          {{ catalog.items.length }} public tracks · {{ categoryCount }} categories
        </span>
      </div>
    </header>

    <div class="home-toolbar">
      <form class="search-form home-search" role="search" @submit.prevent>
        <label class="visually-hidden" for="home-search">Search the public catalogue</label>
        <span class="home-search__icon" aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <circle
              cx="11"
              cy="11"
              r="6.5"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
            />
            <path
              d="m16 16 4.5 4.5"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
            />
          </svg>
        </span>
        <input
          id="home-search"
          ref="searchInput"
          v-model="catalog.query"
          class="field__input home-search__input"
          type="search"
          placeholder="Search titles, artists, albums or genres"
          autocomplete="off"
        />
        <kbd class="home-search__shortcut" aria-hidden="true">/</kbd>
      </form>

      <div class="genre-chips" role="group" aria-label="Filter by category">
        <button
          class="genre-chip"
          :class="{ 'genre-chip--active': !catalog.genre }"
          type="button"
          :aria-pressed="!catalog.genre"
          @click="catalog.genre = ''"
        >
          All
        </button>
        <button
          v-for="name in catalog.genres"
          :key="name"
          class="genre-chip"
          :class="{ 'genre-chip--active': catalog.genre === name }"
          type="button"
          :aria-pressed="catalog.genre === name"
          @click="catalog.genre = catalog.genre === name ? '' : name"
        >
          {{ name }}
        </button>
      </div>
    </div>

    <div v-if="catalog.status === 'loading'" class="song-grid" aria-busy="true" aria-label="Loading tracks">
      <div v-for="index in 8" :key="index" class="song-card song-card--skeleton">
        <div class="skeleton song-card__skeleton-art"></div>
        <div class="skeleton song-card__skeleton-line"></div>
        <div class="skeleton song-card__skeleton-line song-card__skeleton-line--short"></div>
      </div>
    </div>

    <div v-else-if="catalog.status === 'error'" class="state-card state-card--error">
      <h2>The catalogue could not be loaded</h2>
      <p>{{ catalog.error }}</p>
      <button class="button" type="button" @click="catalog.load(true)">Try again</button>
    </div>

    <div v-else-if="!hasResults" class="state-card home-empty">
      <h2 v-if="catalog.query.trim()">No tracks match “{{ catalog.query.trim() }}”</h2>
      <h2 v-else-if="catalog.genre">Nothing in {{ catalog.genre }} yet</h2>
      <h2 v-else>The catalogue is waiting for its first track</h2>
      <p v-if="catalog.items.length === 0">
        Seed the local samples with <code>python manage.py seed_samples --public</code> or upload the
        first song from your library.
      </p>
      <p v-else>Try a different search, or clear the filters to see every public track.</p>
      <button class="button button--ghost" type="button" @click="catalog.resetFilters()">
        Clear filters
      </button>
    </div>

    <ul v-else class="song-grid" aria-label="Public tracks">
      <li v-for="track in catalog.filtered" :key="track.id">
        <SongCard
          :track="track"
          :playing="isPlaying(track)"
          :can-open="auth.isAuthenticated"
          @play="onPlay"
        />
      </li>
    </ul>

    <p v-if="catalog.status === 'ready' && hasResults" class="home-hint">
      Press <kbd>/</kbd> to jump to search. Playback continues when you open your library.
    </p>
  </section>
</template>
