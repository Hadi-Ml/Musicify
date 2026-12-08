# Musicify — Phase 1 lyric player

Front-end prototype for the Musicify lyric platform. It plays a track with
synchronised lyrics, highlights word-level timings when the source provides
them, and lets you re-time every line locally.

- Vue 3 (Composition API) + TypeScript + Vite
- Pinia for player state, Vue Router for `/player/:songId`
- [Lyrica](https://www.npmjs.com/package/lyrica) for LRC parsing, 10 ms sync,
  auto-scroll and click-to-seek
- LRCLIB for line-synced lyrics, plus a bundled word-synced demo

No Django, authentication, uploads, Spotify or Whisper in this phase. The mock
API is shaped like the future backend so the UI can stay unchanged.

## Quick start

### Docker Compose (recommended)

```bash
docker compose up --build
```

Open <http://localhost:5173/player/wonderland>. The service is dev-only.

### Local Node

```bash
cd frontend
npm ci
npm run dev
```

Requires Node 22+. The dev server serves the repository's `samples/` folder as
its public directory, so the audio files can stay outside `frontend/`.

## Scripts

Run these inside `frontend/`:

| Command                | Purpose                             |
| ---------------------- | ----------------------------------- |
| `npm run dev`          | Vite dev server on port 5173        |
| `npm run build`        | Type-check, then production build   |
| `npm run preview`      | Preview the production build        |
| `npm run typecheck`    | `vue-tsc --noEmit`                  |
| `npm test`             | Vitest unit tests (single run)      |
| `npm run lint`         | ESLint                              |
| `npm run format`       | Prettier write                      |
| `npm run format:check` | Prettier check                      |

## Routes

| URL                  | Behaviour                                      |
| -------------------- | ---------------------------------------------- |
| `/`                  | Redirects to `/player/wonderland`              |
| `/player/:songId`    | Player for a catalogue entry                   |
| any unknown path     | Redirects to the default song                  |
| unknown `:songId`    | “Song not found” state                         |

Catalogue: `wonderland`, `kingdom-of-cards`, `said-done`, and `demo-word-sync`
(the licence-clean generated track).

## Media and samples

`samples/*.mp3` contains local, copyrighted reference tracks and is ignored by
git; only the generated `samples/demo/` assets are committed. In development
Vite serves that directory at `/`. For a future backend, set
`VITE_MEDIA_BASE_URL` (see `frontend/.env.example`) to the media origin; the
mock API joins it with the song's `audioFile`.

## Verification

The authoritative checks are manual in Chromium and Firefox:

1. `demo-word-sync`: 4 lines / 29 words, word highlight follows playback, seeks
   re-sync, editor shows 4 rows.
2. `wonderland`: line-synced LRCLIB lyrics (69 lines), seeking to 2:00 lands on
   the matching line, editor shows 69 rows.
3. Stamp, nudge, numeric entry and reset all update the player live; reloading
   keeps the edit; reset clears it.

See [`docs/phase-1-report.md`](docs/phase-1-report.md) for the full design
notes, library comparison, CBR analysis, bundle sizes and known limitations.
