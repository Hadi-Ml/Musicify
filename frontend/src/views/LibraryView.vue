<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import SidePanel from '@/components/SidePanel.vue'
import { createShareLink, type ApiTrack } from '@/api/client'
import { useLibraryStore } from '@/stores/library'
import { usePlayerStore } from '@/stores/player'

const library = useLibraryStore()
const player = usePlayerStore()

const search = ref('')
const panel = ref<'upload' | 'import' | 'edit' | null>(null)

const uploadFile = ref<File | null>(null)
const uploadInput = ref<HTMLInputElement | null>(null)
const uploadTitle = ref('')
const uploadArtist = ref('')
const uploadAlbum = ref('')
const uploadGenre = ref('')
const uploadVisibility = ref('unlisted')
const uploading = ref(false)
const uploadError = ref<string | null>(null)
const uploadMessage = ref<string | null>(null)

const SUPPORTED_UPLOAD = /\.(mp3|wav)$/i

const uploadFileName = computed(() => uploadFile.value?.name ?? '')
const uploadFileSize = computed(() => {
  const bytes = uploadFile.value?.size ?? 0
  if (!bytes) return ''
  const mb = bytes / (1024 * 1024)
  return mb >= 1 ? `${mb.toFixed(1)} MB` : `${(bytes / 1024).toFixed(0)} KB`
})

const spotifyUrl = ref('')
const importing = ref(false)
const importMessage = ref<string | null>(null)

const editingTrack = ref<ApiTrack | null>(null)
const actionError = ref<string | null>(null)
const actionMessage = ref<string | null>(null)
const lastShareUrl = ref<string | null>(null)
const busyTrackId = ref<string | null>(null)

// Filter the already-loaded page immediately, then let the debounced server
// query replace it with matches from the rest of the catalogue.
const visibleTracks = computed(() => {
  const query = search.value.trim().toLowerCase()
  if (!query) return library.items
  return library.items.filter((track) =>
    [track.title, track.artist, track.album, track.genre, ...(track.genres ?? [])].some((value) =>
      value?.toLowerCase().includes(query),
    ),
  )
})

let pollTimer: ReturnType<typeof setInterval> | null = null
let searchTimer: ReturnType<typeof setTimeout> | null = null

function describeError(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause)
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  uploadFile.value = file
  uploadError.value = null
  uploadMessage.value = null
  if (!file) return
  // Mobile pickers can hand over music files that are not MP3/WAV (m4a, opus,
  // flac…). Say so up front instead of letting the submit look like a no-op.
  if (!SUPPORTED_UPLOAD.test(file.name)) {
    uploadError.value = `“${file.name}” is not an MP3 or WAV file. Convert it to MP3 first.`
  }
}

function onPlay(track: ApiTrack): void {
  // Keep the user on the library page; the pinned bar picks up the queue.
  void player.playTrack(track.id, visibleTracks.value)
}

function openEdit(track: ApiTrack): void {
  editingTrack.value = track
  actionError.value = null
  actionMessage.value = null
  lastShareUrl.value = null
  panel.value = 'edit'
}

async function searchTracks(): Promise<void> {
  if (searchTimer) {
    clearTimeout(searchTimer)
    searchTimer = null
  }
  await library.fetchTracks({ q: search.value.trim() })
}

function scheduleSearch(): void {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    searchTimer = null
    void library.fetchTracks({ q: search.value.trim() })
  }, 250)
}

async function submitUpload(): Promise<void> {
  uploadError.value = null
  uploadMessage.value = null
  if (!uploadFile.value) {
    uploadError.value = 'Choose an MP3 or WAV file first.'
    return
  }
  if (!SUPPORTED_UPLOAD.test(uploadFile.value.name)) {
    uploadError.value = `“${uploadFile.value.name}” is not an MP3 or WAV file. Convert it to MP3 first.`
    return
  }
  uploading.value = true
  try {
    const track = await library.upload(uploadFile.value, {
      title: uploadTitle.value.trim(),
      artist: uploadArtist.value.trim(),
      album: uploadAlbum.value.trim(),
      genre: uploadGenre.value.trim(),
      visibility: uploadVisibility.value,
    })
    uploadMessage.value = `Added “${track.title}”. Lyrics are being fetched.`
    uploadFile.value = null
    if (uploadInput.value) uploadInput.value.value = ''
    uploadTitle.value = ''
    uploadArtist.value = ''
    uploadAlbum.value = ''
    uploadGenre.value = ''
  } catch (cause) {
    uploadError.value = describeError(cause)
  } finally {
    uploading.value = false
  }
}

async function submitImport(): Promise<void> {
  importMessage.value = null
  importing.value = true
  try {
    const job = await library.startImport(spotifyUrl.value.trim())
    importMessage.value = `Import queued (${job.status}). This panel refreshes as it progresses.`
    spotifyUrl.value = ''
    startPolling()
  } catch (cause) {
    importMessage.value = describeError(cause)
  } finally {
    importing.value = false
  }
}

async function pollJobs(): Promise<void> {
  const active = library.imports.filter(
    (job) => job.status === 'queued' || job.status === 'running',
  )
  if (active.length === 0) {
    stopPolling()
    return
  }
  for (const job of active) await library.pollImport(job.id)
}

function startPolling(): void {
  if (pollTimer) return
  pollTimer = setInterval(() => void pollJobs(), 2500)
}

function stopPolling(): void {
  if (!pollTimer) return
  clearInterval(pollTimer)
  pollTimer = null
}

async function clearImportHistory(): Promise<void> {
  importMessage.value = null
  try {
    const cleared = await library.clearFinishedImports()
    importMessage.value =
      cleared === 0
        ? 'Nothing to clear.'
        : `Cleared ${cleared} finished import${cleared === 1 ? '' : 's'}.`
  } catch (cause) {
    importMessage.value = describeError(cause)
  }
}

async function addToLibrary(): Promise<void> {
  const track = editingTrack.value
  if (!track) return
  actionError.value = null
  actionMessage.value = null
  busyTrackId.value = track.id
  try {
    await library.addToLibrary(track.id)
    editingTrack.value = library.items.find((item) => item.id === track.id) ?? track
    actionMessage.value = `Added “${track.title}” to your library.`
  } catch (cause) {
    actionError.value = describeError(cause)
  } finally {
    busyTrackId.value = null
  }
}

async function removeTrack(): Promise<void> {
  const track = editingTrack.value
  if (!track) return
  const confirmed = window.confirm(
    `Remove “${track.title}” from your library?\n\nThe shared recording and its audio stay in the catalogue for anyone else already using it.`,
  )
  if (!confirmed) return
  actionError.value = null
  actionMessage.value = null
  busyTrackId.value = track.id
  try {
    await library.removeFromLibrary(track.id)
    editingTrack.value = library.items.find((item) => item.id === track.id) ?? track
    actionMessage.value = `Removed “${track.title}” from your library.`
  } catch (cause) {
    actionError.value = describeError(cause)
  } finally {
    busyTrackId.value = null
  }
}

async function changeVisibility(event: Event): Promise<void> {
  const track = editingTrack.value
  if (!track) return
  const select = event.target as HTMLSelectElement
  const next = select.value as 'public' | 'unlisted' | 'private'
  actionError.value = null
  actionMessage.value = null
  busyTrackId.value = track.id
  try {
    editingTrack.value = await library.setVisibility(track.id, next)
    actionMessage.value = `“${track.title}” is now ${next}.`
  } catch (cause) {
    select.value = track.visibility
    actionError.value = describeError(cause)
  } finally {
    busyTrackId.value = null
  }
}

async function copyShareLink(): Promise<void> {
  const track = editingTrack.value
  if (!track) return
  actionError.value = null
  actionMessage.value = null
  lastShareUrl.value = null
  busyTrackId.value = track.id
  try {
    const { share } = await createShareLink(track.id)
    const url = `${window.location.origin}/share/${share.token}`
    lastShareUrl.value = url
    try {
      await navigator.clipboard.writeText(url)
      actionMessage.value = `Private link for “${track.title}” copied to the clipboard.`
    } catch {
      actionMessage.value = 'Could not access the clipboard — copy the link below.'
    }
  } catch (cause) {
    actionError.value = describeError(cause)
  } finally {
    busyTrackId.value = null
  }
}

onMounted(async () => {
  await library.fetchTracks()
  await library.loadImports()
  if (library.hasActiveImport) startPolling()
})

watch(search, scheduleSearch)

onBeforeUnmount(() => {
  stopPolling()
  if (searchTimer) clearTimeout(searchTimer)
})
</script>

<template>
  <section class="library-view">
    <header class="library-hero library-hero--split">
      <div>
        <p class="track-header__eyebrow">Your collection</p>
        <h1>Your library</h1>
        <p class="muted">
          Every track you saved lives here. Upload audio, edit lyrics without overwriting the shared
          recording, and keep listening while the player follows you around the app.
        </p>
      </div>
      <div class="library-hero__actions">
        <button class="button button--primary" type="button" @click="panel = 'upload'">
          Upload audio
        </button>
        <button class="button button--ghost" type="button" @click="panel = 'import'">
          Import from Spotify
        </button>
        <RouterLink class="button button--ghost" to="/">Browse catalogue</RouterLink>
      </div>
    </header>

    <article class="player-card library-panel library-panel--list">
      <div class="library-toolbar">
        <form class="search-form" @submit.prevent="searchTracks">
          <input
            v-model="search"
            class="field__input"
            type="search"
            placeholder="Search your library"
            aria-label="Search your library"
          />
          <button class="button button--ghost button--small" type="submit">Search</button>
        </form>
      </div>

      <p v-if="library.status === 'loading'" class="muted">Loading your library…</p>
      <p v-if="library.error" class="inline-warning" role="alert">{{ library.error }}</p>
      <p
        v-if="library.searching && library.items.length > 0"
        class="muted search-status"
        role="status"
      >
        Searching…
      </p>
      <div
        v-if="!visibleTracks.length && !library.error && !library.searching"
        class="state-card library-empty"
      >
        <h2>
          <template v-if="search.trim()">No tracks match “{{ search.trim() }}”</template>
          <template v-else>Your library is empty</template>
        </h2>
        <p v-if="search.trim()">Clear the search to see everything you saved.</p>
        <p v-else>
          Save something from the public catalogue, or upload an MP3 to start your collection.
        </p>
        <div class="panel-actions">
          <button class="button button--primary" type="button" @click="panel = 'upload'">
            Upload audio
          </button>
          <RouterLink class="button button--ghost" to="/">Find music on the home page</RouterLink>
        </div>
      </div>

      <ul v-if="visibleTracks.length" class="track-list">
        <li v-for="track in visibleTracks" :key="track.id" class="track-row track-row--calm">
          <button
            class="track-row__play"
            type="button"
            :aria-label="`Play ${track.title}`"
            @click="onPlay(track)"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M8 5.2v13.6L19 12z" />
            </svg>
          </button>

          <div class="track-row__main">
            <RouterLink class="track-row__title" :to="`/player/${track.id}`">
              {{ track.title }}
            </RouterLink>
            <span class="track-row__meta">
              {{ track.artist || 'Unknown artist' }}
              <span v-if="track.album"> · {{ track.album }}</span>
            </span>
          </div>

          <div class="track-row__badges">
            <span v-if="track.genres?.length || track.genre" class="badge">
              {{ track.genres?.length ? track.genres.join(' · ') : track.genre }}
            </span>
            <span class="badge" :class="{ 'badge--ready': track.lyricsStatus === 'ready' }">
              {{ track.lyricsStatus === 'ready' ? 'Lyrics ready' : 'No lyrics' }}
            </span>
            <span v-if="track.inLibrary" class="badge badge--source">In library</span>
            <span v-if="track.visibility !== 'public'" class="badge">{{ track.visibility }}</span>
          </div>

          <div class="track-row__actions">
            <button
              class="icon-button"
              type="button"
              :aria-label="`Edit ${track.title}`"
              @click="openEdit(track)"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path
                  d="M4 20h4l10.5-10.5a2.8 2.8 0 0 0-4-4L4 16v4zM13.5 6.5l4 4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </div>
        </li>
      </ul>
    </article>

    <SidePanel
      :open="panel === 'upload'"
      title="Upload audio"
      subtitle="A second upload of the same recording joins the existing track instead of duplicating it."
      @close="panel = null"
    >
      <form class="auth-form" @submit.prevent="submitUpload">
        <label class="field">
          <span class="field__label">MP3 or WAV</span>
          <input
            ref="uploadInput"
            class="field__input"
            type="file"
            accept="audio/*,.mp3,.wav"
            @change="onFileChange"
          />
          <span v-if="uploadFileName" class="footer-note">
            {{ uploadFileName }}<span v-if="uploadFileSize"> · {{ uploadFileSize }}</span>
          </span>
          <span v-else class="footer-note">
            Keep this page open while the file uploads. Accepted: MP3, WAV.
          </span>
        </label>
        <div class="field-row">
          <label class="field">
            <span class="field__label">Title override</span>
            <input v-model="uploadTitle" class="field__input" type="text" placeholder="From tags" />
          </label>
          <label class="field">
            <span class="field__label">Artist override</span>
            <input
              v-model="uploadArtist"
              class="field__input"
              type="text"
              placeholder="From tags"
            />
          </label>
        </div>
        <div class="field-row">
          <label class="field">
            <span class="field__label">Album override</span>
            <input v-model="uploadAlbum" class="field__input" type="text" placeholder="From tags" />
          </label>
          <label class="field">
            <span class="field__label">Genre</span>
            <input
              v-model="uploadGenre"
              class="field__input"
              type="text"
              placeholder="e.g. Metal"
            />
          </label>
        </div>
        <label class="field">
          <span class="field__label">Visibility</span>
          <select v-model="uploadVisibility" class="field__input">
            <option value="unlisted">Unlisted (library only)</option>
            <option value="public">Public catalogue</option>
            <option value="private">Private</option>
          </select>
        </label>
        <button class="button button--primary" type="submit" :disabled="uploading">
          {{ uploading ? 'Uploading…' : 'Upload track' }}
        </button>
        <p v-if="uploadError" class="inline-warning" role="alert">{{ uploadError }}</p>
        <p v-if="uploadMessage" class="footer-note">{{ uploadMessage }}</p>
      </form>
    </SidePanel>

    <SidePanel
      :open="panel === 'import'"
      title="Import from Spotify"
      subtitle="Uses the server-side downloader when enabled. Imported tracks join the shared catalogue."
      @close="panel = null"
    >
      <form class="auth-form" @submit.prevent="submitImport">
        <label class="field">
          <span class="field__label">Spotify track, album or playlist URL</span>
          <input
            v-model="spotifyUrl"
            class="field__input"
            type="url"
            placeholder="https://open.spotify.com/track/…"
            required
          />
        </label>
        <button class="button button--primary" type="submit" :disabled="importing">
          {{ importing ? 'Queueing…' : 'Queue import' }}
        </button>
        <p v-if="importMessage" class="footer-note">{{ importMessage }}</p>
      </form>

      <div v-if="library.hasFinishedImport" class="import-toolbar">
        <button
          class="button button--ghost button--small"
          type="button"
          @click="clearImportHistory"
        >
          Clear finished imports
        </button>
      </div>

      <ul v-if="library.imports.length" class="import-list">
        <li v-for="job in library.imports" :key="job.id" class="import-row">
          <div class="import-row__body">
            <div>
              <strong>{{ job.status }}</strong>
              <span class="muted">
                · {{ job.processed
                }}<template v-if="job.total">/{{ job.total }}</template> processed ·
                {{ job.landed }} landed, {{ job.failed }} failed
              </span>
            </div>
            <div
              class="import-progress"
              role="progressbar"
              :aria-valuenow="job.progress"
              aria-valuemin="0"
              aria-valuemax="100"
            >
              <span class="import-progress__bar" :style="{ width: `${job.progress}%` }"></span>
            </div>
            <p class="muted import-row__url">{{ job.spotify_url }}</p>
            <p v-if="job.error_message" class="inline-warning">{{ job.error_message }}</p>
          </div>
        </li>
      </ul>
    </SidePanel>

    <SidePanel
      :open="panel === 'edit'"
      :title="editingTrack?.title || 'Track settings'"
      :subtitle="
        editingTrack
          ? `${editingTrack.artist || 'Unknown artist'}${editingTrack.album ? ` · ${editingTrack.album}` : ''}`
          : ''
      "
      @close="panel = null"
    >
      <template v-if="editingTrack">
        <section class="panel-section">
          <h3>Library</h3>
          <div class="panel-actions">
            <RouterLink
              class="button button--primary button--small"
              :to="`/player/${editingTrack.id}`"
              @click="panel = null"
            >
              Open player
            </RouterLink>
            <button
              v-if="!editingTrack.inLibrary"
              class="button button--ghost button--small"
              type="button"
              :disabled="busyTrackId === editingTrack.id"
              @click="addToLibrary"
            >
              Add to my library
            </button>
            <button
              v-else
              class="button button--ghost button--small"
              type="button"
              :disabled="busyTrackId === editingTrack.id"
              @click="removeTrack"
            >
              Remove from my library
            </button>
          </div>
          <p class="footer-note">
            Removing a track only drops your membership. The shared recording, audio and lyrics stay
            available to other listeners.
          </p>
        </section>

        <section v-if="editingTrack.canEditVisibility" class="panel-section">
          <h3>Visibility</h3>
          <label class="field">
            <span class="field__label">Who can open this recording?</span>
            <select
              class="field__input"
              :value="editingTrack.visibility"
              :disabled="busyTrackId === editingTrack.id"
              @change="changeVisibility"
            >
              <option value="public">Public catalogue</option>
              <option value="unlisted">Unlisted — library members only</option>
              <option value="private">Private — owner only</option>
            </select>
          </label>
          <p class="footer-note">Only the uploader or an admin can change shared visibility.</p>
        </section>

        <section
          v-if="editingTrack.canShare && editingTrack.visibility !== 'public'"
          class="panel-section"
        >
          <h3>Private link</h3>
          <p class="muted">
            A read-only link that works without signing in. It expires automatically and can be
            revoked later.
          </p>
          <button
            class="button button--ghost button--small"
            type="button"
            :disabled="busyTrackId === editingTrack.id"
            @click="copyShareLink"
          >
            Copy private link
          </button>
        </section>

        <p v-if="actionError" class="inline-warning" role="alert">{{ actionError }}</p>
        <p v-if="actionMessage" class="footer-note">{{ actionMessage }}</p>
        <p v-if="lastShareUrl" class="footer-note import-row__url">
          <a :href="lastShareUrl">{{ lastShareUrl }}</a>
        </p>
      </template>
    </SidePanel>
  </section>
</template>
