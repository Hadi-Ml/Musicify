# Musicify — shared catalogue lyric player

Musicify plays a track with synchronised lyrics, highlights word-level timings
when the source provides them, and lets you upload audio, import a Spotify
track, and personalise lyrics for your account. The public catalogue is shared:
the same recording, audio bytes and canonical lyrics are reused across users.

- Vue 3 (Composition API) + TypeScript + Vite
- Pinia stores for auth, library and player state; Vue Router for
  `/login`, `/register`, `/library` and `/player/:songId`
- [Lyrica](https://www.npmjs.com/package/lyrica) for LRC parsing, 10 ms sync,
  auto-scroll and click-to-seek
- Django REST API with JWT auth, PostgreSQL, Redis/Celery and LRCLIB/Kugou lyric
  providers
- Poster-driven palette, blurred artwork backdrop, a Spotify-style progress bar
  and a pinned media player while editing
- Debounced live search over the catalogue, and OS media controls/metadata via
  the browser Media Session API
- One download menu for the lyric-embedded MP3, the matching `.lrc`, or both;
  share links open in a centred dialog with a copy button and a generated
  Musicify poster

## How the data model is split

| Model | Meaning |
| --- | --- |
| `catalog.Track` | canonical public recording (title, artists, album, artwork, `track_key`) |
| `catalog.UserSong` | this account's library membership for a track |
| `catalog.AudioBlob` | content-addressed, immutable audio bytes shared by every caller |
| `lyrics.Lyrics` | append-only canonical lyric versions collected from providers |
| `lyrics.UserLyrics` | one private overlay per `(account, track)` |
| `lyrics.LyricsCacheEntry` | persistent cross-user provider cache keyed by `track_key` |

A user editing lyrics never rewrites `Lyrics` or the stored audio. Their edit
is an overlay. A download with embedded lyrics is generated on demand and cached
by the hash of `(audio, lyrics, artwork, embedder version)`; the source blob is
never mutated.

## Quick start

### Docker Compose (recommended)

```bash
cp .env.example .env
docker compose up --build
# Migrations run automatically when the web container starts.
docker compose exec web python manage.py seed_samples --with-lyrics
```

Open <http://localhost:5173/> and create an account. The dev server proxies
`/api` to Django, and Django streams audio/artwork from the backend.

### Local processes

```bash
# Terminal 1 — backend
cd backend
python manage.py migrate
python manage.py seed_samples --with-lyrics   # imports locally available samples
python manage.py runserver

# Terminal 2 — frontend
cd frontend
npm ci
npm run dev
```

Requires Node 22+ and a reachable PostgreSQL/Redis (or override
`DATABASE_URL`/`CACHE_URL` in `.env`). Vite serves no sample directory any more;
audio comes from `/api/audio/<sha256>/`.

## Configuration

Copy `.env.example` to `.env`. The frontend reads `VITE_API_BASE_URL` (default
`/api`) and `VITE_PROXY_TARGET` (default `http://localhost:8000`) from
`frontend/.env`.

Notable backend flags:

- `GOOGLE_OAUTH_CALLBACK_URL` and `GITHUB_OAUTH_CALLBACK_URL` configure the
  OAuth callback URLs. Compose passes the GitHub value to the frontend as
  `VITE_GITHUB_OAUTH_CALLBACK_URL`, so both sides use the same URL.
- `ACCOUNT_EMAIL_VERIFICATION=none` in `config/settings/dev.py`, so local
  registration signs in immediately. Production keeps the mandatory flow.
- `SPOTIFY_IMPORT_ENABLED` is on in dev and off in the shipped defaults.
- `SUNNIFY_BIN` points at the Sunnify CLI used by the importer.

Downloading Spotify audio is copyright exposure for whoever operates the
instance and Sunnify itself is educational-only. Enabling imports is an explicit
operator decision; see [`docs/phase-2-report.md`](docs/phase-2-report.md).

## API at a glance

| Endpoint | Purpose |
| --- | --- |
| `POST /api/auth/login/`, `POST /api/auth/registration/` | JWT login/register |
| `GET /api/auth/user/` | current account |
| `GET /api/songs/?scope=all\|library\|catalogue&q=` | catalogue + library |
| `GET /api/home/` | cached public discovery feed (new, popular, genres, artists) |
| `POST /api/songs/` | upload MP3/WAV |
| `POST /api/songs/{id}/` | add a public track to your library |
| `DELETE /api/songs/{id}/` | remove it from **your** library (the shared track stays) |
| `PATCH /api/songs/{id}/` | change visibility (creator or admin only) |
| `GET /api/songs/{id}/` | detail, lyrics, media URLs, ETag, `canShare`/`canEditVisibility` |
| `GET/PUT/DELETE /api/songs/{id}/lyrics/` | read/save/remove your overlay |
| `POST /api/songs/{id}/lyrics/upload/` | upload a `.lrc` file |
| `POST /api/songs/{id}/lyrics/refresh/` | re-run the provider chain |
| `GET/POST/DELETE /api/songs/{id}/share/` | reuse/create/revoke a read-only share link |
| `GET /api/share/{token}/` | public track payload for a share link (no auth) |
| `GET/POST /api/share/{token}/poster.png` | serve/upload the generated link-preview poster |
| `GET /api/audio/<sha256>/` | byte-range audio stream (`?token=` or `?share=`) |
| `GET /api/artwork/<sha256>/` | artwork stream (`?token=` or `?share=`) |
| `GET /api/songs/{id}/download/?kind=mp3\|lrc&lyrics=mine\|canonical` | lyric-embedded MP3 or matching `.lrc` (`?share=` allowed) |
| `GET/POST /api/imports/` | list/queue Spotify import jobs |
| `GET /api/imports/{id}/` | job detail with `processed` and `progress` |
| `DELETE /api/imports/` | clear the caller's finished/failed imports |

Media URLs are content-addressed and immutable, so the browser can cache them
for a year. `<audio>` and `<img>` cannot send an `Authorization` header, so the
frontend appends `?token=<access>` to media URLs. A share link instead appends
`?share=<token>` and works without a session; the server only allows the exact
blob attached to the shared track. The public `/share/<token>` URL is a small
server-rendered page carrying Open Graph tags for phone link previews (including
the uploaded lyric poster); it redirects humans to the `/listen/<token>` Vue
page, which streams the track with synced lyrics and still offers the MP3/LRC
downloads. Public tracks may be shared by any signed-in listener; private and
unlisted tracks only by their creator or an admin. Lyric writes use `If-Match`
with the ETag from the last read; a stale write returns `409 lyrics_conflict`.
Removing a track from a library deletes only the caller's `UserSong`; the
canonical track, audio blob and any other users' memberships are never touched.

### Web app routes

| Route | View | Purpose |
| --- | --- | --- |
| `/login`, `/register` | `LoginView`, `RegisterView` | JWT session |
| `/library` | `LibraryView` | catalogue/library list; upload, Spotify import, visibility/removal/share live in slide-over panels |
| `/player/:songId` | `PlayerView` | full player, playlist drawer, lyric editor and settings |
| `/share/:token` | `SharedView` | read-only public playback of a shared track |

The frontend is a Vue SPA served separately from Django, which is a pure JSON and
media API. Django templates are deliberately not used for app pages: the audio
element must survive route changes, and auth state, navigation, panels and the
persistent player all live in one Vue tree. `App.vue` mounts `GlobalPlayer.vue`,
which owns the single `<audio>` element and stays mounted for the whole session.
The typed client lives in `frontend/src/api/client.ts`; Pinia stores are
`stores/auth.ts`, `stores/library.ts` and `stores/player.ts`.

## Scripts

Run these inside `frontend/`:

| Command | Purpose |
| --- | --- |
| `npm run dev` | Vite dev server on port 5173 |
| `npm run build` | Type-check, then production build |
| `npm run preview` | Preview the production build |
| `npm run typecheck` | `vue-tsc --noEmit` |
| `npm test` | Vitest unit tests (single run) |
| `npm run lint` | ESLint |
| `npm run format` | Prettier write |
| `npm run format:check` | Prettier check |

## Verification

```bash
cd backend && python -m pytest
cd frontend && npm run typecheck && npm test && npm run lint && npm run build
```

See [`docs/phase-1-report.md`](docs/phase-1-report.md) for the player/editor
design and [`docs/phase-2-report.md`](docs/phase-2-report.md) for the backend,
provider chain, import pipeline and the Phase 2.5 catalogue/overlay update.
