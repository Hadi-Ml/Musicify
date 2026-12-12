<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import SongCard from '@/components/SongCard.vue'
import PosterArt from '@/components/PosterArt.vue'
import HorizontalShelf from '@/components/HorizontalShelf.vue'
import type { ApiCardTrack, ApiHomeArtist, ApiHomeGenre } from '@/api/client'
import { useAuthStore } from '@/stores/auth'
import { useCatalogStore } from '@/stores/catalog'
import { usePlayerStore } from '@/stores/player'

const auth = useAuthStore()
const catalog = useCatalogStore()
const player = usePlayerStore()

const searchInput = ref<HTMLInputElement | null>(null)
const logoMark = `${import.meta.env.BASE_URL}brand/musicify-mark.png?v=2`

let searchTimer: ReturnType<typeof setTimeout> | null = null

const featured = computed(() => catalog.popular[0] ?? catalog.newReleases[0] ?? null)
const stats = computed(() => catalog.stats)
const browseMode = computed(() => catalog.isBrowsing)

function isPlaying(track: ApiCardTrack): boolean {
  return player.song?.id === track.id && player.isPlaying
}

function onPlay(track: ApiCardTrack, queue: ApiCardTrack[]): void {
  if (player.song?.id === track.id) {
    void player.togglePlayback()
    return
  }
  void player.playTrack(track.id, queue)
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

function chooseGenre(name: string): void {
  catalog.selectGenre(name)
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function chooseArtist(artist: ApiHomeArtist): void {
  const next = artist.name
  catalog.activeGenre = ''
  if (catalog.query === next) void catalog.search()
  else catalog.query = next
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

function playFeatured(): void {
  if (featured.value) onPlay(featured.value, catalog.popular)
}

function genreStyle(genre: ApiHomeGenre): Record<string, string> {
  return genre.posterUrl ? { '--genre-image': `url(${JSON.stringify(genre.posterUrl)})` } : {}
}

function initials(name: string): string {
  const words = name
    .split(/\s+/)
    .map((word) => word.replace(/[^a-z0-9]/gi, ''))
    .filter(Boolean)
  if (words.length === 0) return 'M'
  return words
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? '')
    .join('')
}

function clearFilters(): void {
  catalog.clearFilters()
  searchInput.value?.focus()
}

watch(
  () => catalog.query,
  () => {
    if (searchTimer) clearTimeout(searchTimer)
    if (!catalog.query.trim() && !catalog.activeGenre) {
      catalog.resetSearch()
      return
    }
    // Typing should feel instant while still collapsing bursts of keystrokes
    // into a single catalogue request.
    searchTimer = setTimeout(() => {
      searchTimer = null
      void catalog.search()
    }, 260)
  },
)

onMounted(() => {
  void catalog.load()
  window.addEventListener('keydown', onShortcut)
})

onBeforeUnmount(() => {
  if (searchTimer) clearTimeout(searchTimer)
  window.removeEventListener('keydown', onShortcut)
})
</script>

<template>
  <section class="home-view">
    <form class="home-search home-search--top" role="search" @submit.prevent="catalog.search()">
      <label class="visually-hidden" for="home-search">Search the public catalogue</label>
      <span class="home-search__icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" stroke-width="1.8" />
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
        placeholder="Search songs, artists, albums or genres"
        autocomplete="off"
      />
      <kbd class="home-search__shortcut" aria-hidden="true">/</kbd>
    </form>

    <header v-if="browseMode" class="home-hero">
      <div class="home-hero__copy">
        <p class="home-hero__eyebrow">
          <img class="home-hero__mark" :src="logoMark" alt="" width="28" height="28" />
          Public catalogue
        </p>
        <h1 class="home-hero__title">Every song has a line worth catching.</h1>
        <p class="home-hero__lead">
          Discover what the community is sharing, follow the words as they play, and keep the music
          going while you explore.
        </p>
        <div class="home-hero__actions">
          <RouterLink v-if="auth.isAuthenticated" class="button button--primary" to="/library">
            Open your library
          </RouterLink>
          <RouterLink v-else class="button button--primary" to="/register">
            Create an account
          </RouterLink>
          <button v-if="featured" class="button button--ghost" type="button" @click="playFeatured">
            <svg class="home-hero__play-icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M8 5.2v13.6L19 12z" />
            </svg>
            Play featured
          </button>
        </div>
        <p v-if="stats.tracks" class="home-hero__note">
          {{ stats.tracks }} {{ stats.tracks === 1 ? 'track' : 'tracks' }}
          <template v-if="stats.artists"> · {{ stats.artists }} artists</template>
          <template v-if="stats.genres"> · {{ stats.genres }} genres</template>
        </p>
      </div>

      <div v-if="featured" class="home-hero__feature">
        <div class="home-hero__feature-art">
          <PosterArt
            :url="featured.posterUrl"
            :title="featured.title"
            :artist="featured.artist"
            size="lg"
            :show-caption="false"
          />
          <span class="home-hero__feature-badge">Trending</span>
        </div>
        <div class="home-hero__feature-copy">
          <p class="home-hero__feature-kicker">Featured track</p>
          <p class="home-hero__feature-title">{{ featured.title }}</p>
          <p class="home-hero__feature-artist">
            {{ featured.artist || 'Unknown artist' }}
            <span v-if="featured.genre"> · {{ featured.genre }}</span>
          </p>
        </div>
      </div>
    </header>

    <template v-if="browseMode">
      <div
        v-if="catalog.status === 'loading'"
        class="home-loading"
        aria-busy="true"
        aria-label="Loading the public catalogue"
      >
        <div v-for="row in 2" :key="row" class="home-section">
          <div class="skeleton home-section__skeleton-title"></div>
          <div class="home-row home-row--skeleton" aria-hidden="true">
            <div v-for="index in 6" :key="index" class="song-card song-card--skeleton">
              <div class="skeleton song-card__skeleton-art"></div>
              <div class="skeleton song-card__skeleton-line"></div>
              <div class="skeleton song-card__skeleton-line song-card__skeleton-line--short"></div>
            </div>
          </div>
        </div>
      </div>

      <div v-else-if="catalog.status === 'error'" class="state-card state-card--error">
        <h2>The catalogue could not be loaded</h2>
        <p>{{ catalog.error }}</p>
        <button class="button" type="button" @click="catalog.load(true)">Try again</button>
      </div>

      <template v-else>
        <section
          v-if="catalog.newReleases.length"
          class="home-section"
          aria-labelledby="home-new-title"
        >
          <div class="home-section__head">
            <div>
              <h2 id="home-new-title" class="home-section__title">New releases</h2>
              <p class="home-section__hint">Fresh additions to the public catalogue.</p>
            </div>
          </div>
          <HorizontalShelf label="New releases">
            <li v-for="track in catalog.newReleases" :key="track.id">
              <SongCard
                :track="track"
                :playing="isPlaying(track)"
                can-open
                @play="onPlay($event, catalog.newReleases)"
              />
            </li>
          </HorizontalShelf>
        </section>

        <section
          v-if="catalog.popular.length"
          class="home-section"
          aria-labelledby="home-popular-title"
        >
          <div class="home-section__head">
            <div>
              <h2 id="home-popular-title" class="home-section__title">Popular right now</h2>
              <p class="home-section__hint">The tracks listeners keep in their libraries.</p>
            </div>
          </div>
          <HorizontalShelf label="Popular right now">
            <li v-for="track in catalog.popular" :key="track.id">
              <SongCard
                :track="track"
                :playing="isPlaying(track)"
                can-open
                @play="onPlay($event, catalog.popular)"
              />
            </li>
          </HorizontalShelf>
        </section>

        <section
          v-if="catalog.genres.length"
          class="home-section"
          aria-labelledby="home-genres-title"
        >
          <div class="home-section__head">
            <div>
              <h2 id="home-genres-title" class="home-section__title">Browse by genre</h2>
              <p class="home-section__hint">Jump straight into a mood.</p>
            </div>
          </div>
          <ul class="genre-grid">
            <li v-for="genre in catalog.genres" :key="genre.name">
              <button
                class="genre-tile"
                :class="{ 'genre-tile--fallback': !genre.posterUrl }"
                :style="genreStyle(genre)"
                type="button"
                @click="chooseGenre(genre.name)"
              >
                <span v-if="!genre.posterUrl" class="genre-tile__veil" aria-hidden="true"></span>
                <span v-if="!genre.posterUrl" class="genre-tile__monogram" aria-hidden="true">
                  {{ initials(genre.name) }}
                </span>
                <span class="genre-tile__body">
                  <strong class="genre-tile__name">{{ genre.name }}</strong>
                  <span class="genre-tile__count">
                    {{ genre.trackCount }} {{ genre.trackCount === 1 ? 'track' : 'tracks' }}
                  </span>
                </span>
              </button>
            </li>
          </ul>
        </section>

        <section
          v-if="catalog.artists.length"
          class="home-section"
          aria-labelledby="home-artists-title"
        >
          <div class="home-section__head">
            <div>
              <h2 id="home-artists-title" class="home-section__title">Artists to follow</h2>
              <p class="home-section__hint">Voices shaping the shared catalogue.</p>
            </div>
          </div>
          <HorizontalShelf label="Artists to follow" list-class="artist-row">
            <li v-for="artist in catalog.artists" :key="artist.id">
              <button class="artist-card" type="button" @click="chooseArtist(artist)">
                <span class="artist-card__avatar">
                  <img v-if="artist.posterUrl" :src="artist.posterUrl" alt="" loading="lazy" />
                  <span v-else class="artist-card__initials">{{ initials(artist.name) }}</span>
                </span>
                <span class="artist-card__name">{{ artist.name }}</span>
                <span class="artist-card__meta">
                  {{ artist.trackCount }} {{ artist.trackCount === 1 ? 'track' : 'tracks' }}
                </span>
              </button>
            </li>
          </HorizontalShelf>
        </section>

        <div
          v-if="!catalog.newReleases.length && !catalog.popular.length"
          class="state-card home-empty"
        >
          <h2>The catalogue is waiting for its first track</h2>
          <p>
            Seed the local samples with <code>python manage.py seed_samples --public</code> or
            upload the first song from your library.
          </p>
          <RouterLink v-if="auth.isAuthenticated" class="button" to="/library">
            Upload a track
          </RouterLink>
        </div>
      </template>
    </template>

    <section v-else class="home-results" aria-live="polite">
      <div class="home-results__head">
        <div>
          <p class="home-results__eyebrow">
            {{ catalog.activeGenre ? 'Genre' : 'Search results' }}
          </p>
          <h2 class="home-results__title">
            <template v-if="catalog.query.trim()">“{{ catalog.query.trim() }}”</template>
            <template v-else>{{ catalog.activeGenre }}</template>
          </h2>
          <p v-if="catalog.searchStatus === 'ready'" class="home-results__count">
            {{ catalog.resultCount }}
            {{ catalog.resultCount === 1 ? 'track' : 'tracks' }}
            <template v-if="catalog.activeGenre && catalog.query.trim()">
              in {{ catalog.activeGenre }}
            </template>
          </p>
        </div>
        <button class="button button--ghost button--small" type="button" @click="clearFilters">
          Clear filters
        </button>
      </div>

      <div class="genre-chips" role="group" aria-label="Filter by genre">
        <button
          class="genre-chip"
          :class="{ 'genre-chip--active': !catalog.activeGenre }"
          type="button"
          :aria-pressed="!catalog.activeGenre"
          @click="catalog.clearGenre()"
        >
          All genres
        </button>
        <button
          v-for="genre in catalog.genres"
          :key="genre.name"
          class="genre-chip"
          :class="{ 'genre-chip--active': catalog.activeGenre === genre.name }"
          type="button"
          :aria-pressed="catalog.activeGenre === genre.name"
          @click="catalog.selectGenre(genre.name)"
        >
          {{ genre.name }}
        </button>
      </div>

      <div
        v-if="catalog.searchStatus === 'loading'"
        class="song-grid"
        aria-busy="true"
        aria-label="Searching the catalogue"
      >
        <div v-for="index in 8" :key="index" class="song-card song-card--skeleton">
          <div class="skeleton song-card__skeleton-art"></div>
          <div class="skeleton song-card__skeleton-line"></div>
          <div class="skeleton song-card__skeleton-line song-card__skeleton-line--short"></div>
        </div>
      </div>

      <div v-else-if="catalog.searchStatus === 'error'" class="state-card state-card--error">
        <h2>The search could not be completed</h2>
        <p>{{ catalog.searchError }}</p>
        <button class="button" type="button" @click="catalog.search()">Try again</button>
      </div>

      <div
        v-else-if="catalog.searchStatus === 'ready' && catalog.results.length === 0"
        class="state-card home-empty"
      >
        <h2>No tracks match these filters</h2>
        <p>Try a different spelling, a broader genre, or clear the filters.</p>
        <button class="button button--ghost" type="button" @click="clearFilters">
          Clear filters
        </button>
      </div>

      <ul v-else-if="catalog.results.length" class="song-grid" aria-label="Catalogue results">
        <li v-for="track in catalog.results" :key="track.id">
          <SongCard
            :track="track"
            :playing="isPlaying(track)"
            can-open
            @play="onPlay($event, catalog.results)"
          />
        </li>
      </ul>
    </section>
  </section>
</template>
