# Musicify — Phase 2 Technical Report

**Status:** Phase 2.5 complete — shared `Track`/`UserSong` catalogue, server-stored
canonical and per-user lyrics, streaming media, and a real frontend API client
**Date:** 10 December 2026
**Scope:** lyric-collection pipeline (LRCLIB + Kugou), LRC canonicalisation,
on-demand lyric-embedded exports, Spotify import via Sunnify, the shared
catalogue split, per-user lyric overlays, and the frontend integration.

> Sections 1–9 describe the Phase 2 baseline. Section 10 records the Phase 2.5
> changes that supersede the `Song` schema and the deferred-edit decision.

---

## 1. The backend as inherited

The Django project was added by a coworker without documentation. Phase 2 keeps
its structure rather than replacing it.

**Apps** (`backend/apps/`):

| App | Responsibility |
| --- | --- |
| `core` | `UUIDModel`, `Notification`, `AuditLog`, health endpoint |
| `accounts` | single `Account` table with a `role` discriminator; `RegisteredUser`/`Admin` proxies; JWT + allauth auth |
| `catalog` | `Song`, `Artist`, `SongArtist`, `AudioFile`, `FileScanResult`, `ShareLink` |
| `lyrics` | append-only `Lyrics` versions, `TranscriptionJob` |
| `moderation` | `Report`, `ModerationAction` |
| `analytics` | `ViewEvent`, `Recommendation` |
| `ingest` | **new in Phase 2** — `ImportJob` and the Spotify import pipeline |

**Notable inherited properties:**

- Every model declares its own UUID primary key; `core.UUIDModel` exists but is
  only used by `Notification` and `AuditLog`. New models follow the local
  convention (own UUID PK) instead of mixing patterns.
- `Account` uses email as `USERNAME_FIELD`. `Song.owner` is non-null with
  `PROTECT`.
- DRF defaults to `IsAuthenticated` with a scoped throttle backend. Every new
  throttle scope must be registered in `DEFAULT_THROTTLE_RATES`, including in
  `config/settings/test.py`, or the request fails with
  `ImproperlyConfigured`.
- `AuditLog` and `Notification` are written by services, not signals.
- Lyric versions are **append-only**: `Lyrics.save()` rejects edits to
  `lrc_text`/`source`/version number, and a partial unique constraint guarantees
  one active version per song.

**Prerequisite fix:** `backend/requirements-dev.txt` had lost its
`-r requirements.txt` line. Because `backend/Dockerfile` runs
`pip install -r requirements-dev.txt`, the image was building without Django or
DRF. The line is restored, and `requests==2.34.2` is now pinned in
`requirements.txt` (it was already present in the venv but undeclared).

---

## 2. Lyric providers

### 2.1 Provider matrix (from live checks, not assumptions)

| Source | Wire contract | Auth | Sync level | Verdict |
| --- | --- | --- | --- | --- |
| **LRCLIB** | `lrclib.net/api/get`, `/api/search` | none, CORS-open | line + some word | **Primary.** Implemented |
| **Kugou** | `krcs.kugou.com/search` → `lyrics.kugou.com/download` | none | KRC syllable, plain LRC fallback | **Implemented.** Word-level converter |
| **Unison** | `unison.betterlyrics.org/lyrics?v=<videoId>` | reads work unauthenticated | TTML richsync / LRC / plain | Deferred: keyed by YouTube video id, thin coverage |
| **YouTube Music** | innertube/`ytmusicapi` | none, bot-sensitive | line | Deferred with Unison (shared video-id resolution) |
| **Better Lyrics** | one aggregate at `lyrics.api.dacubeking.com` | **Cloudflare Turnstile captcha** mints the token | richsync TTML | **Stub.** A server cannot obtain a token |
| **LyricsPlus** | `lyricsplus.prjktla.com` | — | — | **Stub.** DNS no longer resolves |

Two consequences are baked into the design:

1. **Better Lyrics cannot be a server provider.** Its lyric sources share one
   captcha-gated aggregate. Automating that is a captcha bypass, which we do not
   do. A user-supplied token is the only viable path.
2. **Unison and YouTube Music are one adapter pair.** Unison is addressed by
   YouTube video id, so a Unison adapter needs a YouTube search step first —
   exactly the dependency YouTube Music needs. They belong in the same batch,
   with `ytmusicapi` as the only heavyweight dependency.

The GPL-3.0 licence on Better Lyrics' code is another reason not to copy it; the
stubs record the observed behaviour only.

### 2.2 What the chain does

`apps/lyrics/providers/registry.py`:

1. asks each configured provider in order, isolating failures per provider;
2. collects usable candidates (instrumental answers are reported separately);
3. ranks by **format**, then **sync level**, then chain order;
4. the service layer stores the winner as a new append-only version.

`CachedProvider` wraps every provider: hits and negative answers are cached in
Redis with versioned keys, so a normalisation or ranking change can invalidate
the whole cache by bumping `CACHE_VERSION`.

Kugou credentials (`accesskey`) expire within seconds: search and download are
always back-to-back and the key is never cached.

---

## 3. LRC canonicalisation and server/client parity

`apps/lyrics/lrc.py` is the Python counterpart of
`frontend/src/utils/lyricsFormat.ts`. It implements:

- `detect_format` → `plain` / `lrc` / `enhanced-lrc`;
- `is_fully_word_timed` → a mixed file is treated as **line level**, because a
  single untagged line breaks Lyrica's word mode for the whole song;
- `normalize_lrc` → strips provider spacing, normalises line endings;
- `strip_word_tags` → line-level fallback;
- `validate_lrc` → size/line caps, null-byte rejection, ascending timestamps;
- `parse_sync_lines` → absolute line times with `[offset:]` applied;
- `rank_candidates` / `pick_best`.

**Hard rule for converters:** every timed, non-empty line must carry at least
one `<mm:ss.xx>` word tag. `converters/krc.py` guarantees this even when the
source line has no word segments, and a test asserts the output passes
`is_fully_word_timed`.

If the frontend rules change, both sides must change together; otherwise the
server may store enhanced LRC that the browser silently renders as line-level.

---

## 4. Lyric-embedded exports

`apps/catalog/embedding.py` writes the frames below into a **derived export**,
never into the stored audio blob. `apps/catalog/exports.py` copies the immutable
source to `MEDIA_ROOT/exports/<digest>.mp3` and embeds there.

| Frame | Purpose |
| --- | --- |
| `SYLT` (`format=2`, milliseconds) | line-level sync, readable by ordinary players |
| `TXXX:LYRICS` | the exact canonical text, word tags included |
| `TXXX:LYRICS_FORMAT` | `plain` / `lrc` / `enhanced-lrc` |
| `USLT` | plain text for players without sync support |
| `APIC` | cover art when supplied |
| `TIT2` / `TPE1` / `TALB` | title / artist / album |

There is no standard ID3 frame for word-level timings, hence the dual
representation: `SYLT` for interoperability and `TXXX:LYRICS` for lossless
round-tripping.

Existing `USLT`/`SYLT`/`TXXX:LYRICS` frames are replaced in the export rather
than duplicated (most Spotify downloads already carry an unsynchronised
`USLT`), and the source file's mode is preserved. `exports.py` writes to a
temporary copy in the same directory, `fsync`s it, and moves it into place with
`os.replace`. The digest covers the audio hash, lyric text, artwork and
embedder version, so repeated downloads of the same inputs reuse one file. A
corrupt or missing source fails before anything is written, and the canonical
`AudioBlob` is never touched.

The older `embed_audio_file` task path is retained for tooling, but the HTTP
download endpoint always uses the derived export. The catalog API no longer
serves embedded files as canonical audio.

---

## 5. Spotify import

### 5.1 Why a subsystem rather than a script

A public "import this Spotify link" feature needs durable progress, quotas,
ownership and an off switch. A bare Celery task id cannot report *which* tracks
failed or *why*.

`apps/ingest/`:

```
models.py     ImportJob (status, counters, failed_titles, error_code)
spotify.py    Sunnify subprocess + tolerant NDJSON parser, typed errors
services.py   gating, URL validation, event → catalogue rows, quota, follow-ups
tasks.py      import_spotify(job_id)
views.py      POST/GET /api/imports/, GET /api/imports/{id}/
```

**Sunnify invocation (fixed contract):**

```
sunnify download <url> --out <MEDIA_ROOT>/imports/<job_id> \
        --format mp3 --quality 320 --no-lyrics --json
```

`--no-lyrics` is mandatory. Without it Sunnify writes plain LRCLIB text next to
the file without creating a `Lyrics` row, which desynchronises the editor. Our
provider chain collects lyrics afterwards, then `embed_audio_file` writes them
into the MP3.

The PyQt6 core is never imported: Sunnify's licence is educational-only, and we
only speak its CLI contract.

### 5.2 Schema change

The canonical model is now `Track`, with `Track.spotify_track_url` and
`UserSong` carrying library membership. The same source-type contract applies:

| `source_type` | `spotify_track_url` | `AudioFile` |
| --- | --- | --- |
| `spotify_link` | required | forbidden |
| `spotify_download` | required | allowed |
| `uploaded_file` | forbidden | allowed |

`AudioFile.clean()` now rejects audio only for `spotify_link`. Without this
migration a downloaded track would be unrepresentable.

### 5.3 Ownership

`Song.owner` is non-null and `PROTECT`, so imports are attributed to a dedicated
system account (`SPOTIFY_IMPORT_OWNER_EMAIL`, default
`system@musicify.local`), created on demand with an unusable password. This keeps
provenance honest instead of assigning public imports to a random user.

### 5.4 Gating

| Control | Behaviour |
| --- | --- |
| `SPOTIFY_IMPORT_ENABLED` | `False` in base and `.env.example`; `True` in dev settings |
| Daily limit | `SPOTIFY_IMPORT_DAILY_LIMIT` (3/24 h in base, 1000 in tests) |
| One active import | a second `queued`/`running` job returns `409` |
| Quota | `Account.upload_quota_mb` is finally used (`SPOTIFY_IMPORT_REQUIRE_QUOTA`); dev exempts it |
| Throttle | `spotify_import` scope, `10/hour`, POST only |
| Auth | every endpoint requires an authenticated account |
| Visibility | list = own jobs; detail = owner or admin, otherwise `404` |

Import statuses: `queued → running → succeeded | partial | failed`. Counters and
`failed_titles` are exposed to the client. Re-running the same playlist is
idempotent: `Song` rows key on the unique `spotify_track_url` and existing audio
is reported as `skipped`.

### 5.5 Legal and operational surface

Enabling the flag makes the instance download Spotify audio on demand. That is
copyright exposure for the operator, not just the user, and Sunnify's own
licence is educational-only. `SPOTIFY_IMPORT_ENABLED=False` is therefore the
shipped default, with an explicit disclaimer in `.env.example`.

Runtime requirements:

- `ffmpeg` (already in the image);
- `sunnify` on PATH (`pip install "sunnify-spotify-downloader @ git+https://github.com/sunnypatell/sunnify-spotify-downloader.git"`),
  or `docker compose build --build-arg INSTALL_SUNNIFY=true`;
- `libglib2.0-0` for PyQt6 even in headless mode (added to the image);
- optional `SUNNIFY_COOKIES_FILE` for YouTube bot checks;
- the importer is skipped with `sunnify_not_installed` when the binary is
  absent, rather than failing the job silently.

---

## 6. Lyric edit persistence (implemented in Phase 2.5)

This section records the original design decision. It is now implemented as
`lyrics.UserLyrics`, with the changes listed in section 10.

### 6.1 Current state (Phase 1 / 1.1)

- Edits live only in `localStorage`:
  `musicify:edits:v2:<songId>` = `{ version: 2, format, lines, linesCounts, times, savedAt }`.
  Legacy v1 timing records are still read.
- The key uses the **slug** (`wonderland`), not a database id.
- There is no API, no per-user storage and no server validation. Clearing the
  browser profile loses the edits.
- `PUT /api/songs/{id}/timing-edits` in the Phase 1 report is a proposal only.
- Server-side collection now exists, but the editor still saves snapshots; the
  two representations are not yet connected.

### 6.2 Next-phase design

```
LyricsEdit
  id            UUID pk
  account       FK accounts.Account      (CASCADE)
  song          FK catalog.Song          (CASCADE)
  lrc_text      TextField                (canonical LRC or enhanced LRC)
  base_version  FK lyrics.Lyrics NULL    (which provider version this overlays)
  created_at / updated_at
  UNIQUE (account, song)
```

- `GET /api/songs/{id}/lyrics` returns the base version **plus** the caller's
  overlay when authenticated.
- `GET /api/songs/{id}/lyric-edit` → `{ lrcText, baseVersionId, updatedAt }` or
  `204`.
- `PUT /api/songs/{id}/lyric-edit` validates LRC (parseable, monotonic
  timestamps, line/size caps), upserts, returns the stored text.
- `DELETE` restores the base.
- `lyrics.Lyrics` is **never** touched by this endpoint; it stays append-only
  and moderation-owned. The overlay is personal.
- If `baseVersionId` no longer matches the active version (lyrics were
  refreshed), the server returns `409` with the new base so the client can
  rebase or discard.

### 6.3 Three prerequisites for that design

1. **Canonical text.** The API must speak LRC text, never a Lyrica snapshot.
   `serializeLrc()` (the inverse of the editor's parser) must land in
   `frontend/src/utils/lyricsPatch.ts` before the endpoint exists.
2. **Stable normalisation.** A refresh that changes line indices silently
   corrupts every stored `times` array. `apps/lyrics/lrc.py` is now the single
   normaliser; the cache key is versioned so a change can invalidate stale
   answers.
3. **Slug → UUID migration.** On first load after the API switch, move
   `musicify:edits:v2:<slug>` to the UUID key once, then delete the old key.
   Otherwise every existing edit disappears.

---

## 7. API surface added

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/imports/` | POST | queue a Spotify import (`202`); `403` disabled, `409` active job, `429` limit |
| `/api/imports/` | GET | caller's import jobs |
| `/api/imports/{id}/` | GET | progress detail (owner or admin) |

Still to do: a production image without the dev requirements. The frontend now
talks to `/api/songs`, so `mockApi` and the browser LRCLIB chain have been
removed.

---

## 8. Verification

All commands run inside `backend/` with the project virtualenv.

| Check | Result |
| --- | --- |
| `python manage.py check` | clean |
| `python -m pytest` | **131 passed** (Phase 2.5) |
| LRC parity cases | word/LRC/plain/mixed, offset, unsorted timestamps, null bytes |
| KRC round-trip | payload decode + uniformly word-tagged output |
| LRCLIB/Kugou providers | mocked HTTP: match, fallback, duration rejection, errors |
| Embedding round-trip | real `samples/demo/word-sync.mp3`, SYLT + TXXX + USLT + APIC read back |
| Local sample run | 3 reference tracks (LRCLIB) + demo embedded into `samples/embedded/`; all 4 verified, `ffmpeg -f null` decodes cleanly |
| Embed idempotency | second run returns `unchanged` |
| Import service | create, resume-safe re-run, quota, partial, typed Sunnify failure |
| Import API | disabled, invalid URL, queue, conflict, list isolation, admin detail |

---

## 9. File map (Phase 2)

**Created**

```
backend/apps/lyrics/
  lrc.py
  cache.py
  tasks.py
  providers/{__init__,base,http,lrclib,kugou,registry,stubs}.py
  converters/{__init__,krc}.py
  tests/{test_lrc,test_krc_converter,test_lrclib,test_kugou,test_services,test_cache}.py
backend/apps/catalog/
  embedding.py
  tasks.py
  tests/{test_embedding,test_embed_tasks}.py
backend/apps/ingest/
  apps.py  models.py  spotify.py  services.py  tasks.py
  serializers.py  views.py  urls.py  admin.py
  migrations/0001_initial.py
  tests/{test_spotify_parser,test_services,test_api}.py
backend/apps/catalog/migrations/0002_*.py
backend/apps/lyrics/migrations/0002_*.py
backend/conftest.py            (moved from tests/conftest.py so app tests share fixtures)
docs/phase-2-report.md
```

**Modified**

```
backend/requirements.txt          + requests==2.34.2
backend/requirements-dev.txt      restored -r requirements.txt
backend/config/settings/base.py   providers, cache TTLs, Spotify/Sunnify config, throttle scope, apps.ingest
backend/config/settings/dev.py    imports enabled, quota exempt
backend/config/settings/test.py   deterministic providers, eager imports, throttle
backend/config/urls.py            /api/imports
backend/apps/catalog/models.py    spotify_download source + constraint + clean()
backend/apps/lyrics/models.py     provider_name
backend/apps/lyrics/admin.py      provider_name column
backend/apps/lyrics/services.py   resolve_and_store / get_active_lyrics / snapshot
backend/Dockerfile                libglib2.0-0, git, optional Sunnify install
.env.example                      lyrics + import configuration
docs/phase-1-report.md            limitation #3 points here
frontend/src/services/lyrics/index.ts   fallback note
```

**Remaining**

- `ytmusic.py` + `unison.py` (requires `ytmusicapi`).
- A production image without the dev requirements (Phase 2.5 shipped the
  catalogue endpoints, `serializeLrc`, server overlays and the real frontend
  client; see section 10).

---

## 10. Phase 2.5 — shared catalogue and server-stored lyrics

### 10.1 Schema

`Song`/`SongArtist` were replaced by a recording-centric split:

```
catalog.Track          canonical recording (track_key, visibility, spotify_url, artwork)
catalog.UserSong       (account, track) library membership + import/save/upload source
catalog.AudioBlob      content-addressed bytes (sha256), shared across tracks/users
catalog.AudioFile      track -> blob attachment
catalog.Artwork        content-addressed cover art
lyrics.Lyrics          append-only canonical versions (provider/moderation owned)
lyrics.UserLyrics      one overlay per (account, track), with origin edited/uploaded
lyrics.LyricsCacheEntry  persistent provider cache keyed by track_key
```

`Track.track_key` is normalised `(title, artist, album, duration, isrc/spotify
id)`. Uploads deduplicate on bytes plus metadata; a second user uploading the
same recording gets a `UserSong` membership, not a duplicate track or blob.

### 10.2 API

- `GET /api/songs/` supports `scope=all|library|catalogue` and `q`.
- `GET /api/songs/{id}/` embeds canonical-or-overlay lyrics plus `lyricsEtag`
  and the `canShare`/`canEditVisibility` capability flags.
- `POST /api/songs/{id}/` adds a public track to the caller's library.
- `DELETE /api/songs/{id}/` removes only the caller's `UserSong`. The canonical
  `Track`, its `AudioBlob`, canonical lyrics and every other user's membership
  are preserved.
- `PATCH /api/songs/{id}/` accepts `{"visibility": "public|unlisted|private"}`.
  Only the track creator (or an admin) may change shared visibility; a library
  member receives `403 not_owner`.
- `PUT /api/songs/{id}/lyrics/` validates LRC and upserts the overlay. It
  honours `If-Match`; a stale ETag returns `409 lyrics_conflict` with the current
  ETag. `DELETE` removes the overlay and restores canonical lyrics.
- `POST /api/songs/{id}/lyrics/upload/` accepts UTF-8 `.lrc` as an overlay.
- `POST /api/songs/{id}/lyrics/refresh/` re-runs the provider chain.
- `GET/POST/DELETE /api/songs/{id}/share/` reuses, creates or revokes a
  read-only `ShareLink`. Public tracks may be shared by any signed-in
  listener; private and unlisted tracks only by their creator or an admin.
  Links expire after `SHARE_LINK_TTL_DAYS` (default 30, `0` = never).
- `/share/<token>` is a server-rendered landing page carrying Open Graph tags
  (title, lyric excerpt, cover/poster image, audio) so phone link previews work;
  it redirects to the Vue `/listen/<token>` page, which streams the track with
  synced lyrics and keeps the MP3/LRC download menu.
- `GET/POST /api/share/<token>/poster.png` serves the generated share poster and
  accepts an authenticated upload from the link creator, so the preview card can
  show the same lyric poster as the share dialog.
- `GET /api/share/{token}/` returns the track payload without a session and
  rewrites `audioUrl`/`posterUrl` with `?share=<token>`.
- `GET /api/audio/<sha256>/` and `/api/artwork/<sha256>/` stream content-
  addressed media with Range and long-lived immutable caching. They accept a
  session `?token=`, or a `?share=` token scoped to the shared track's exact
  blob/artwork.
- `GET /api/songs/{id}/download/?kind=mp3|lrc&lyrics=mine|canonical` returns a
  cached derived MP3 or the exact matching `.lrc`; both use the same
  `Artist - Title` filename stem so players can pair them. `?share=` grants
  canonical-only download access.
- `DELETE /api/imports/` clears the caller's finished/failed jobs while active
  jobs keep running. Import detail includes `processed` and `progress` for the
  UI progress bar.

Canonical `Lyrics` are never mutated by a user edit and are shared by every
account. The overlay is private.

### 10.3 Cross-user caching

Two layers avoid repeating lyric work:

1. The existing versioned Redis cache wraps provider HTTP calls.
2. `LyricsCacheEntry` persists the resolved candidate/miss by `track_key`, so a
   new user or process can reuse an answer even after Redis expires.

A lyric write reuses the same canonical track; it does not re-fetch providers.

### 10.4 Import enrichment

Installed Sunnify versions emit sparse `track_done` events
(`title`, `artists`, `file`, `bytes`) without Spotify IDs, album or duration.
The importer now runs `sunnify info <url> --json` first and matches each event
to its metadata record by title/artist, falling back to the job URL for a
single-track import and to the file's own tags for title/album/duration/artwork.
This keeps re-imports idempotent on `spotify_track_url`.

### 10.5 Frontend

- `src/api/client.ts` — JWT login/register/refresh, catalogue, upload, lyrics,
  visibility, share-link, import and clear-history calls; retries once after
  refreshing an expired access token.
- `src/stores/auth.ts` — bootstrap/session state and router guards.
- `src/stores/library.ts` — catalogue/library scope, search, upload, visibility,
  library removal, import polling, progress-ready job state and history clearing.
- `src/stores/player.ts` — loads a `Track` from the API, owns queue/transport
  state (next, previous, shuffle, repeat, queue reset on sign-out), streams
  media with `?token=`, saves/removes/refreshes lyrics and tracks ETags. The
  actual `<audio>` element is owned by `components/GlobalPlayer.vue`, so
  playback survives route changes.
- `components/GlobalPlayer.vue` — the pinned player bar on the library and
  shared shell: one-line synced lyric, progress bar, transport and volume. It is
  hidden on the full player and public share pages but its audio element stays
  mounted, so navigation never interrupts playback.
- `components/SeekBar.vue` — the shared Spotify-style range input used by both
  players for a simple, draggable progress timeline.
- `src/views/{Login,Register,Library}View.vue` — auth and the catalogue/library
  UI. Library rows are reduced to play, lyric/visibility badges and a pencil;
  upload, Spotify import, visibility, removal and share links live in
  `SidePanel` drawers.
- `src/views/PlayerView.vue` — full player, playlist/queue drawer, lyric editor
  and timing tools. The old top song chips were replaced by the queue drawer.
- `src/views/SharedView.vue` — read-only `/share/:token` playback for a share
  link, reachable without an account.
- `src/utils/lyricsPatch.ts` now has `serializeLrc()`, the inverse of the editor
  parser, so edits are stored as canonical LRC rather than a Lyrica snapshot.
- `src/data/songs.ts`, `src/api/mockApi.ts` and the browser LRCLIB chain were
  removed; Vite no longer serves `samples/`.

### 10.6 Verification

| Check | Result |
| --- | --- |
| Backend suite | 139 passed |
| Frontend typecheck / tests / lint / build | clean (48 tests) |
| Local sample seed (4 tracks) | audio blobs shared, canonical lyrics stored |
| Two users, same upload | one `Track`, one `AudioBlob`, two `UserSong` rows |
| Library removal | removes only the caller's `UserSong`; track and other memberships remain |
| Visibility | creator/admin `PATCH` succeeds; library member gets `403 not_owner` |
| Lyric overlay | ETag save, other user still canonical, stale write `409`, delete restores |
| Share links | create/reuse/revoke; anonymous `/api/share/{token}/` and `?share=` media work; same blob without token is `404` |
| Import polish | `processed`/`progress` fields; `DELETE /api/imports/` keeps active jobs |
| Media | byte ranges and `?token=` streaming work |
| Export | embedded overlay returned; source blob hash unchanged |
| Cache | second resolve served from `LyricsCacheEntry` without provider calls |
| Spotify track `6mAuw7R6u4vlNneuBgnC8K` | imported “How” / The Neighbourhood, artwork + duration, lyrics resolved, export downloaded |

### 10.7 Genres and duplicate-aware imports

`Track.genre` remains the primary display value for older clients, but genres
are now many-to-many (`Genre` + `Track.genres`). `assign_genres()` normalises
composite tags such as `Alternative & Rock/Rock Pop`, creates the shared
`Genre` rows and mirrors the first value back to `Track.genre`.

Metadata sources, in order:

1. An explicit upload field.
2. The file's own ID3 `TCON` frame (read by `read_audio_metadata`).
3. Deezer's keyless public API (`apps/catalog/genre_lookup.py`), used as a
   best-effort background fill. Results and misses are cached; a timeout never
   fails an upload or import. `manage.py backfill_genres` applies the same
   lookup to rows created before enrichment existed.

Imports now preflight the metadata pass against `Track`/`AudioFile` before
calling Sunnify. A collection whose tracks all already have audio finishes
without downloading anything, and a partially present album calls Sunnify once
per missing track URL instead of re-downloading the whole album. One stuck
download is killed after `SUNNIFY_DOWNLOAD_TIMEOUT` (30 minutes by default)
and surfaces as `sunnify_timeout` instead of pinning a worker forever.
