# Musicify — Phase 1 Technical Report

**Status:** complete (front end only)
**Date:** 8 December 2026
**Scope:** synced lyric player, lyric-timing editor, local mock data, Docker
Compose development environment, verification and bundle analysis.

---

## 1. Executive summary

Phase 1 delivers a Vue 3 player that synchronises lyrics to an audio element,
prioritises word-level enhanced LRC, re-syncs after seeking, and exposes a
timing editor with stamping, nudging, direct timestamp entry and local
persistence. A licence-clean word-synced demo track is generated and committed;
the three reference tracks are loaded from the local `samples/` directory with
line-synced lyrics from LRCLIB.

Key numbers:

| Metric                         | Result                                              |
| ------------------------------ | --------------------------------------------------- |
| Unit tests                     | 26 passing in 3 files                               |
| Type-check / lint / formatting | clean                                               |
| Production JS                  | 130.77 kB minified, 49.08 kB gzip                   |
| Production CSS                 | 12.27 kB minified, 3.56 kB gzip                     |
| Production HTML                | 0.45 kB, 0.29 kB gzip                               |
| `@ffmpeg/*` in production      | none (not a dependency, no reference in `dist/`)    |
| Browser verification           | Chrome 158.0.8127.36 and Firefox 161.0.1           |
| Container                      | Node 22.23.5 / npm 10.9.9, one `frontend` service   |

No Django, authentication, uploads, Spotify or Whisper code exists in this
phase. The mock API mirrors the intended backend response shape.

---

## 2. Scope

In scope:

- one route, `/player/:songId`, plus `/` and fallback redirects;
- line-level LRC and enhanced (word-level) LRC;
- playback with 10 ms sync, auto-scroll, active-line and active-word styling,
  click-to-seek;
- timing editor with tap-to-stamp, ±10/±100 ms nudges, numeric input,
  validation, reset, live reflection and `localStorage` persistence;
- hard-coded song catalogue + configurable audio base URL;
- LRCLIB as the only live lyric provider;
- generated, licence-clean word-synced demo;
- Docker Compose with a single front-end service;
- ESLint, Prettier, Vitest, production build and browser checks.

Out of scope: backend, auth, audio upload, transcription, Spotify, playlist
management, a drag marker, Playwright, Safari verification.

---

## 3. Architecture

```
main.ts
  └─ App.vue
      └─ vue-router ── /player/:songId ── PlayerView.vue
                                            ├─ Pinia player store (state)
                                            ├─ mockApi.ts
                                            │    ├─ data/songs.ts
                                            │    └─ services/lyrics/
                                            │         ├─ index.ts (resolve)
                                            │         └─ lrclib.ts (fetch + cache)
                                            ├─ useLyricEngine.ts
                                            │    ├─ Lyrica instance
                                            │    ├─ in-place times patching
                                            │    └─ editsStorage.ts (localStorage)
                                            └─ TimingEditor.vue
                                                 └─ engine.setLineTime / nudge / seek
```

### Data flow

1. `PlayerView` watches `route.params.songId` and calls `store.load()`.
2. `mockApi.loadSong()` returns `{ ...SongDefinition, audioUrl, lyrics }`.
   Lyrics are either the bundled demo file or the result of the provider chain.
3. The store owns song metadata, playback snapshots, editor rows and dirty
   state. It does **not** own the Lyrica instance.
4. `useLyricEngine` creates exactly one Lyrica instance for the current
   `(audio, container, lyrics)` triple. It applies saved timings once, then
   patches the live timestamp array on every edit.
5. `TimingEditor` renders rows derived from `Lyrica.getData()` and emits edits
   back to the engine.
6. The engine writes accepted edits to `localStorage` and updates the DOM
   `data-time` attributes, so click-to-seek and the running sync loop both see
   the new timings without a re-instantiation.

The Pinia store is deliberately instance-free so Lyrica's non-serialisable DOM
and audio references never enter devtools state.

---

## 4. Requirement traceability

| Requirement                                | Implementation                                                                    |
| ------------------------------------------ | --------------------------------------------------------------------------------- |
| Vue 3 Composition API, Vite, Pinia, Router | `frontend/`, `<script setup lang="ts">`, `src/stores/player.ts`, `src/router`      |
| Single route `/player/:songId`             | `src/router/index.ts`; `/` and unknown paths redirect to the default song          |
| Mock API, hard-coded lyrics + audio URL    | `src/api/mockApi.ts`, `src/data/songs.ts`; `VITE_MEDIA_BASE_URL` override          |
| Mature lyric library, no custom sync loop  | Lyrica 1.0.9 provides parsing, 10 ms sync, scroll and click-to-seek                |
| Line-level sync + re-sync after seek       | Lyrica's `seeked` handler and timestamp search; verified at 20 s and 2:00          |
| Word-level enhanced LRC as priority        | Format detection ranks enhanced above line/plain; demo exercises 29 word timings   |
| Tap-to-stamp                               | Per-row `Stamp` button and `Space` for the selected row                            |
| Nudge buttons                              | ±10 ms and ±100 ms per row                                                         |
| Numeric timestamp input                    | `mm:ss.cc` (also accepts `[mm:ss.xx]`, `mm:ss:cc`); invalid input is rejected       |
| Live reflection                            | `getData().times` is patched in place, so Lyrica's interval sees it immediately     |
| `localStorage` persistence                 | `musicify:edits:v1:<songId>`, schema-checked on read                               |
| No drag marker                             | No drag UI is rendered                                                             |
| Docker Compose, one frontend service       | `docker-compose.yml` + `frontend/Dockerfile`; no database/backend services         |
| No UI library                              | hand-written scoped CSS, no component framework                                    |
| TypeScript                                 | strict `vue-tsc`, local typings for Lyrica                                         |
| ESLint / Prettier / Vitest                 | configured and clean                                                               |
| No unapproved dependencies                 | Vue, Router, Pinia, Lyrica + approved dev tooling only                             |
| No `@ffmpeg/*` in production bundle        | verified; ffmpeg was used only offline to generate the demo MP3                    |
| English technical report                   | this document                                                                      |

---

## 5. Library evaluation

The lyric-player decision was the only significant third-party risk. Both
candidates would remove the need for a custom parser and scroll loop, but they
differ fundamentally in how they tick.

| Criterion                    | `lyrica@1.0.9`                                                        | `lrc-audio-player@0.2.3`                                     |
| ---------------------------- | --------------------------------------------------------------------- | ------------------------------------------------------------ |
| Sync mechanism               | Own 10 ms `setInterval`, re-indexes after `seeked`                    | Native `timeupdate` only (~4 Hz in Chrome)                    |
| Enhanced LRC word timing     | Yes (`isAdvanced` + `doAdvanced`, word-level DOM highlighting)        | No word-level renderer                                        |
| Auto-scroll                  | Yes, centred active line, wheel/touch pause/resume                    | No built-in scroll engine                                     |
| Click-to-seek                | Yes (`.lyric` `data-time`)                                            | Not built in                                                  |
| Renderer / styling hooks     | `.lyric`, `.passed`, `.active`, per-word `<p>` elements               | Minimal markup                                                |
| TypeScript declarations      | None in 1.0.9 (local `src/types/lyrica.d.ts` added)                  | No                                                            |
| Maintenance surface          | Small but unmaintained; no `destroy()`                                | Small; sync delegated to `timeupdate`                         |
| Decision                     | **Selected**                                                          | Rejected: 4 Hz updates and no renderer/scroll                 |

`lyrica@1.0.9` was chosen because word-level highlighting and smooth line
transitions are core requirements. A custom parser/sync loop was explicitly
avoided: it would need LRC + enhanced LRC parsing, binary search, seek handling,
scroll damping, click-to-seek and accessibility, all of which already exist in
Lyrica.

The API surface actually used is small: the constructor, `start()`, `pause()`,
`goTo({ index })`, `getCurrent()` and `getData()`. Local typings mirror those
calls only; they are not a full upstream definition.

### 5.1 Lyrica 1.0.9 caveats and workarounds

Lyrica ships no TypeScript types and no `destroy()` method. Three engineering
decisions follow:

1. **One instance per song/epoch.** The audio element and lyric container are
   keyed by `lyricsEpoch`, so a lyric refresh or song change unmounts both nodes.
   The engine keeps references to the exact nodes it attached to; an old
   instance's anonymous listeners remain on detached nodes and are collected
   with them.
2. **Do not empty the container on teardown.** Lyrica's `seeked` listener can
   still fire on a detached audio element. If the container was cleared first,
   its scroll renderer throws on a missing `.lyric` child. Vue already removes
   or replaces the node, so manual clearing was removed.
3. **Pre-warm the first active line in advanced mode.** In Lyrica 1.0.9,
   seeking while no line has `.active` and the target is line 0 compares
   `Number(null)` with `0`, skips line activation and then throws while querying
   `.active p`. A synchronous `start()` + `pause()` immediately after
   construction creates the first active line and avoids the bug. The only
   side effect is that the first line is styled active before playback begins
   in word-synced mode.

These are documented in code comments so a future library upgrade can re-test
and remove them.

---

## 6. Playback design

### 6.1 Format detection and normalisation

`src/utils/lyricsFormat.ts` detects the format without parsing timings:

- **plain** — no `[mm:ss.xx]` line timestamp;
- **lrc** — has line timestamps, but at least one timed, non-empty line lacks a
  `<mm:ss.xx>` word tag;
- **enhanced-lrc** — every timed, non-empty line is fully word-tagged.

Mixed files are expressly treated as line-level and word tags are stripped
before handing them to Lyrica. This is required: Lyrica's advanced parser
assumes a uniform file, and mixed input misaligns `linesCounts`.

Providers often insert a space after each timestamp. `normalizeLrc()` removes
that padding and normalises line endings; it does not otherwise rewrite the
lyric text. `stripWordTags()` is the fallback for mixed files.

Candidate ranking is provider-independent: enhanced > line > plain, stable for
ties. This means a future word-synced provider automatically wins over the
line-synced LRCLIB result.

### 6.2 Lyrica lifecycle

The engine:

1. resolves the audio element, lyric container and `ResolvedLyrics` object;
2. tears down any previous instance (`pause()` only);
3. creates one instance in `type: 'sync'` mode with
   `animations: { type: 'scroll', autoScroll: true, wheelScroll: true,
   touchScroll: true, changeOnclick: true, activeLineAlignment: 'center' }`;
4. stores `getData().times` as the original timing snapshot;
5. applies saved edits, if their format matches and their length/order validate;
6. rebuilds editor rows and starts the instance if audio is already playing.

`isAdvanced` and `doAdvanced` are both enabled only for `enhanced-lrc`; this
makes Lyrica render a `<div class="lyric">` per line with one `<p>` per word.
Line-level LRC renders one `<p class="lyric">` per line.

### 6.3 Seeking and re-sync

Lyrica attaches its own `seeked` listener and binary-searches the timestamp
array, then re-applies the active line/word classes. No custom seek logic is
needed. Verified behaviour:

- demo track, seek to 20 s while playing → active line "Tap a line to fix the
  timing", four active words, two passed lines;
- WONDERLAND, seek to 2:00 while playing → "Wonder-wonder-wonderland (wonder,
  wonder)";
- paused seek to 4 s in the demo → first line active again.

The engine additionally mirrors `timeupdate`, `loadedmetadata`, `play`, `pause`
and `seeked` into Pinia for the transport clock and editor highlighting. These
listeners are removed in the `audioEl` watcher cleanup and on unmount.

### 6.4 Styling and accessibility

Active, passed and upcoming lines have distinct colour/opacity/scale states;
active words get their own highlight. The lyric stage masks its top and bottom
edges and hides scrollbars while remaining keyboard-scrollable. Reduced-motion
users get near-instant transitions through `prefers-reduced-motion`. Buttons
are native `<button>` elements with labels/titles; the lyric stage has an
`aria-label`. The editor is a labelled `<section>` with per-row labelled
timestamp inputs.

---

## 7. Timing editor

### 7.1 Interaction model

Each parsed line becomes one row:

- **select** — click anywhere on the row;
- **stamp** — the row's `Stamp` button, or `Space` while the row is selected.
  Stamping sets the line start to the current audio time and advances the
  selection by one line. Space is ignored while focus is in an input, textarea,
  select, button, audio element or contenteditable element, so normal keyboard
  use is not hijacked;
- **nudge** — ±10 ms and ±100 ms;
- **numeric entry** — `00:12.34`; also accepts `[00:12.34]`, `00:12.340` and
  `00:12:34` (centiseconds). Invalid input is marked red and the field reverts
  to the last valid value;
- **seek** — the arrow button calls Lyrica's `goTo({ index })`, which seeks to
  the line start plus Lyrica's 0.2 s click offset;
- **reset** — confirms, restores the original parsed timings and clears the
  stored edit.

Selection is independent of playback, so the user can stamp the next line while
the previous one plays. Clicking a row does not seek; the seek button is
explicit.

### 7.2 Data model and patch semantics

`buildEditorLines()` projects `getData()` into:

```ts
interface EditorLine {
  index: number
  startMs: number
  endMs: number
  originalStartMs: number
  text: string
  wordCount: number
}
```

`patchLineStart()` mutates `data.times` in place:

- **line-level** — the new start is clamped to `[previousStart + 1,
  nextStart - 1]`; the last line is clamped to the track duration. `clampLineTime`
  rounds to centiseconds and guarantees a strictly increasing array.
- **word-level** — the block is shifted rigidly by the same delta, so gaps
  between words inside a line are preserved. The block end must stay before the
  next line; if the block cannot fit after the previous line, the edit is
  rejected (`changed: false`). A block whose word timestamps are identical
  remains identical.

Rigid shifting is deliberate. The editor edits line starts, not individual
words; independently rounding each word would accumulate drift (for example,
seven words each rounding by 0.5 ms). The engine passes the raw delta to every
timestamp.

### 7.3 Live reflection without re-instantiation

Lyrica's sync loop captures the `times` array by reference. The engine calls
`instance.getData()`, patches that array, and immediately updates each
`.lyric` node's `data-time` attribute. Consequences:

- the playing line/word highlight updates within one 10 ms tick;
- click-to-seek uses the new line start;
- no second Lyrica instance is constructed, so no duplicate listeners or
  scroll handlers accumulate;
- the editor rows are rebuilt from the same array.

### 7.4 Persistence and validation

Storage key: `musicify:edits:v1:<songId>`.

```ts
interface SavedEdits {
  format: 'lrc' | 'enhanced-lrc'
  times: number[]
  savedAt: number
}
```

On load, edits are applied only if:

- the format matches the parsed format;
- the array length equals the parsed timestamp count;
- every value is a finite non-negative number;
- values are non-decreasing.

This prevents stale edits from a changed lyric source from corrupting the
player. A failed check silently falls back to the provider's timings. The LRCLIB
cache is separate (`musicify:lrclib:v1:<artist>::<track>`, 7-day TTL) so a lyric
refresh can invalidate both independently. “Refresh lyrics” confirms when local
edits exist, then clears the cache and saved edits for that song.

### 7.5 Editor limitations

- Edits are local only; there is no export/upload path in Phase 1.
- Word-level edits move the whole line block; individual words are not editable.
- There is no undo history or multi-song diff view.
- The persistence schema is tied to the current parsed timestamp count, so a
  provider change invalidates (but does not crash) old edits.
- `Space` stamping uses the audio time at the keydown moment; rapid repeated
  taps are limited by normal key-repeat suppression.
- When advanced mode is active, the pre-warm workaround shows line 1 as active
  at 0:00 before its real start.

---

## 8. Lyric providers and demo content

### 8.1 LRCLIB

`src/services/lyrics/lrclib.ts` calls:

```
GET https://lrclib.net/api/get
    ?track_name=...
    &artist_name=...
    &duration=<rounded seconds>
    [&album_name=...]
```

Verified response headers include `access-control-allow-origin: *` and
`access-control-expose-headers: retry-after`, so a browser-only front end can
read the JSON without a proxy. A successful response contains `syncedLyrics`
and/or `plainLyrics`; `instrumental: true` yields no candidate.

Behaviour:

- 404 → no candidate, no error;
- other non-2xx → provider failure is collected and surfaced;
- 6 s overall timeout via `AbortSignal.timeout` (combined with an optional
  caller signal through `AbortSignal.any`);
- normalized synced lyrics preferred; plain lyrics accepted as a fallback;
- results cached for 7 days in `localStorage`, keyed by artist and track name.

Only WONDERLAND, Kingdom Of Cards and Said & Done are configured, and all three
live behind the same public endpoint. The UI distinguishes “LRCLIB” from
“Local demo” with a source badge and a format badge.

### 8.2 TTML providers deferred

Word-synced sources such as Unison, Better Lyrics and LyricsPlus were
investigated and deliberately deferred:

- they return TTML, not enhanced LRC, and Lyrica only parses LRC/enhanced LRC;
- Better Lyrics requires an API key and has CORS constraints;
- the LyricsPlus upstream used for evaluation was unavailable;
- adding a TTML parser would be a new, unapproved dependency or a custom parser,
  which Phase 1 explicitly avoids.

The provider interface (`LyricsProvider`, `LyricsCandidate`) is ready for them.
When a TTML decision is made, the correct path is a server-side normaliser in
Phase 2 that emits enhanced LRC (or a dedicated TTML renderer), not a browser
hack.

### 8.3 Generated word-synced demo

`samples/demo/word-sync.lrc` contains 4 lines and 29 word timestamps. The audio
is generated locally by `frontend/scripts/generate-demo-assets.mjs` using
eSpeak NG 1.52.0 and FFmpeg n9.1 (`libmp3lame`, 192 kbps, 44.1 kHz stereo). It
is 35.23 s and 847,038 bytes. The text is original and licence-clean:

```
Musicify brings the lyrics close to you
Watch every word light up on cue
Tap a line to fix the timing
Now the song and the text are aligning
```

The generator writes both the MP3 and the enhanced LRC, so the asset can be
reproduced without downloading copyrighted material. The three reference MP3s
are ignored by git; only `samples/demo/` is committed.

---

## 9. Audio assets and CBR analysis

### 9.1 Probe method

A custom MP3 frame walker skipped the ID3v2 tag, parsed MPEG-1 Layer III frame
headers and recorded every frame length. This matters because a naïve byte scan
also finds false sync words inside embedded album art: WONDERLAND's ID3 tag
contains a JPEG and produces one bogus 145-byte "frame" at offset 4,651. After
skipping the ID3 tag, the frame chain is clean.

| File                 | Bytes      | ID3v2 bytes | MPEG frames | Frame sizes (count)     | Bitrate    | Xing/Info/VBRI |
| -------------------- | ---------- | ----------- | ----------- | ----------------------- | ---------- | -------------- |
| WONDERLAND           | 8,176,993  | 280,700     | 7,557       | 1045 (6,785), 1044 (772) | 320 kbps  | none           |
| Kingdom Of Cards     | 10,622,128 | 155,386     | 10,017      | 1045 (8,994), 1044 (1,023) | 320 kbps | none           |
| Said Done            | 8,350,330  | 153,107     | 7,845       | 1045 (7,043), 1044 (802) | 320 kbps  | none           |
| Generated demo       | 847,038    | 45          | 1,351       | 627 (1,267), 626 (84)   | 192 kbps  | LAME "Info" tag |

Durations reported by `ffprobe`: 197.333 s, 261.600 s and 204.867 s for the
reference tracks; 35.230 s for the demo.

### 9.2 Why no CBR conversion was needed

The two frame sizes (1044/1045 bytes at 320 kbps) are the expected MPEG-1 Layer
III padding pattern, not variable bitrate. The absence of `Xing`, `Info` and
`VBRI` headers means there is no VBR seek table and no VBR duration estimator.
The bitrate is constant across the whole file.

That matters for a browser player: for VBR MP3s without a Xing header, browsers
can report an incorrect `duration` and seek imprecisely, which would desync the
lyrics. These files are already CBR, so transcoding would only lose quality and
add an offline step. No conversion was performed.

The generated demo carries a LAME `Info` tag because `libmp3lame` writes one
even for CBR output. Its audio frames are still constant (626/627 bytes), so it
behaves as CBR. The tag is harmless for local playback.

The dev server also answers byte-range requests with `206 Partial Content`
(verified with `Range: bytes=0-1023`), which browsers use for precise seeking.

---

## 10. Production build and bundle

`npm run build` runs `vue-tsc --noEmit` first, then `vite build`.

| Asset                  | Raw       | Gzip     |
| ---------------------- | --------- | -------- |
| `assets/index-*.js`    | 130.77 kB | 49.08 kB |
| `assets/index-*.css`   | 12.27 kB  | 3.56 kB  |
| `index.html`           | 0.45 kB   | 0.29 kB  |
| **Total**              | 143.49 kB | 52.93 kB |

- 43 modules transformed; Lyrica and Vue are bundled into the single JS chunk.
- `dist/` contains only `index.html` and the two assets. No audio, no samples,
  no source maps by default.
- `grep -ril ffmpeg dist` returns nothing. `@ffmpeg/*` is not in
  `package.json`/`package-lock.json`; FFmpeg exists only as a host tool used to
  generate the demo MP3. The production bundle has no media-processing code.
- `publicDir` is `../samples` only for `vite serve`; it is `false` for
  `vite build`, which is what prevents copyrighted samples from entering
  `dist/`.

The bundle is intentionally small because there is no UI component library, no
state persistence plugin, no i18n framework and no audio-processing library.

---

## 11. Docker Compose development environment

Files:

- `docker-compose.yml` — one service, `frontend`;
- `frontend/Dockerfile` — `node:22-alpine`, `npm ci`, copy source;
- `frontend/.dockerignore` — excludes `node_modules`, `dist`, logs.

Configuration:

```yaml
services:
  frontend:
    build: ./frontend
    working_dir: /workspace/frontend
    command: npm run dev -- --host 0.0.0.0
    ports: ["5173:5173"]
    volumes:
      - .:/workspace
      - frontend_node_modules:/workspace/frontend/node_modules
    environment:
      VITE_MEDIA_BASE_URL: ""
```

The repository root is bind-mounted at `/workspace` so Vite can serve
`../samples` as its dev public directory. A named volume keeps the container's
`node_modules` out of the host tree. There is no backend, database, proxy or
production server in the Compose file.

Verified:

```
docker compose up -d --build
GET /player/demo-word-sync              → 200
GET /demo/word-sync.mp3                 → 200 audio/mpeg, 847,038 bytes
GET /demo/word-sync.lrc                 → 200, 537 bytes
GET /1_1%20-%20WONDERLAND...mp3         → 200 audio/mpeg, 8,176,993 bytes
byte range 0-1023                       → 206 Partial Content
```

HMR works through the bind mount. The container uses Node 22 (matching the
`engines`-style expectation for Vite 8), while the host verification used Node
26.13.1; both produced the same build.

---

## 12. Verification

### 12.1 Automated

| Check                  | Result                                        |
| ---------------------- | --------------------------------------------- |
| `npm run typecheck`    | clean                                         |
| `npm test`             | 26 tests, 3 files, all passing                |
| `npm run lint`         | clean                                         |
| `npx prettier --check` | clean                                         |
| `npm run build`        | successful, sizes above                       |

Test coverage:

- `time.test.ts` — timestamp format/parse variants, negative/NaN handling,
  clamping, transport clock.
- `lyricsFormat.test.ts` — enhanced/line/plain detection, mixed-file fallback,
  metadata and empty timed lines, normalisation, word-tag stripping, candidate
  ranking.
- `lyricsPatch.test.ts` — editor projection, line-level clamping, word block
  rigid shift, overlap rejection, saved-timing validation, in-place mutation
  preserving the array reference.

### 12.2 Browser verification (authoritative)

Headless Chrome 158.0.8127.36 (CDP) and headless Firefox 161.0.1 (Marionette)
were driven against the Docker-hosted dev server. Autoplay flags/prefs were
enabled only for the test harness; the application still respects browser
autoplay policy.

| Scenario                          | Chrome                                   | Firefox                                  |
| --------------------------------- | ---------------------------------------- | ---------------------------------------- |
| Demo loads 4 lines / 29 words     | pass; badges “Word-synced …”, “Local demo” | pass; duration 35.23 s, readyState 4     |
| Playback highlights line + words  | pass                                     | pass; 2 active words at 3.65 s           |
| Seek to 20 s while playing        | line 3 + 4 words                         | line 3 + 4 words, 2 passed lines         |
| Paused seek to 4 s                | first line active                        | first line active                        |
| Editor rows                       | 4 (demo), 69 (WONDERLAND)                | 4 (demo)                                 |
| Numeric entry                     | 00:02.00 stored and reflected live       | —                                        |
| Stamp                             | selected line updates, selection advances | line 2 stamped at 10.88 s                |
| Nudge                             | +100 ms reflected in input/DOM/storage   | 9.50 → 9.60 s, stored 9600 ms            |
| Reset                             | input 09.60 → 09.50, `data-time` 9500, storage removed | stored edits cleared        |
| Persistence after reload          | edited row and 29 words restored         | —                                        |
| SPA song switching                | demo → Kingdom (38 lines) → demo (4 lines), no duplicate DOM | —                        |
| Missing song                      | “Song not found” state                   | —                                        |
| Unknown path                      | redirects to `/player/wonderland`        | —                                        |
| WONDERLAND via LRCLIB             | 69 lines, LRCLIB badge, seek 2:00 correct | 69 lines, no warning, duration 197.333  |
| Console exceptions                | none after the Lyrica workarounds        | none observed                            |

The manual checklist in `README.md` is the short version for a reviewer.
Safari was not tested and no compatibility claim is made.

### 12.3 Known browser caveats

- The app uses `AbortSignal.any` / `AbortSignal.timeout`; these require a
  modern browser (roughly Safari 17.4+). Older browsers would need a small
  fallback.
- Autoplay is subject to each browser's policy; playback begins on a user
  gesture in normal use.
- The dev-only sample serving relies on Vite; production must provide
  `VITE_MEDIA_BASE_URL` or same-origin media.

---

## 13. Limitations and risks

1. **LRCLIB is a live third-party dependency.** A 6 s timeout, no retry loop and
   no server-side cache. A future backend should proxy/cache lyrics so the UI
   does not depend on the public service's rate limits or availability.
2. **No TTML provider yet.** Word-level playback is demonstrated by the bundled
   enhanced LRC; the three reference tracks are line-level.
3. **Edits are local-only.** The UI has no export or upload. Phase 2 needs an
   API and conflict policy.
4. **Word blocks move rigidly.** Per-word editing is out of scope.
5. **Lyrica is unmaintained and untyped.** Local typings and two documented
   workarounds isolate the risk. A future upgrade should re-run the browser
   checks; a replacement renderer can be swapped behind `useLyricEngine`.
6. **Editor rows are tied to parsed timestamp counts.** Changing the provider
   or lyric text invalidates saved edits safely but silently.
7. **No Safari verification.** CSS mask/backdrop-filter and `AbortSignal` APIs
   are the areas to check first.
8. **Mobile layout is responsive but was not interaction-tested on physical
   devices.** The editor row actions wrap to a second line below 760 px.
9. **Refresh semantics.** “Refresh lyrics” intentionally discards local timings
   (with confirmation); users cannot merge refreshed lyrics with old edits.
10. **No service worker/offline mode.** Only the LRCLIB response and timing
    edits are stored in `localStorage`.
11. **Refreshing lyrics replaces the audio element.** Playback stops and returns
    to 0:00; the timing edits are also discarded after confirmation. This keeps
    the Lyrica lifecycle deterministic and avoids stale sync state.

---

## 14. Proposed Phase 2 API surface

The mock API was designed to make the switch mechanical. A Django backend can
expose:

| Endpoint                              | Method | Response / purpose                                      |
| ------------------------------------- | ------ | ------------------------------------------------------- |
| `/api/songs`                          | GET    | `SongDefinition[]` catalogue                            |
| `/api/songs/{id}`                     | GET    | metadata + audio URL + lyric summary                    |
| `/api/songs/{id}/lyrics`              | GET    | `{ content, format, provider, wordTimed }` (enhanced LRC preferred) |
| `/api/songs/{id}/lyrics/refresh`      | POST   | invalidate server/provider cache, return new lyrics     |
| `/api/songs/{id}/audio`               | GET    | audio stream with `Accept-Ranges`/`Content-Range`       |
| `/api/songs/{id}/timing-edits`        | GET    | current user's `{ format, times, updatedAt }`           |
| `/api/songs/{id}/timing-edits`        | PUT    | replace timings after server-side validation            |

The front end already speaks in these shapes (`ResolvedSong`, `ResolvedLyrics`,
`SavedEdits`). Authentication and per-user storage are deliberately deferred;
Phase 1 uses a song-keyed local store.

---

## 15. Reproduction

```bash
# Docker
docker compose up --build
# → http://localhost:5173/player/wonderland

# Local
cd frontend
npm ci
npm run dev

# Quality gates
npm run typecheck
npm test
npm run lint
npx prettier --check .
npm run build
grep -ril ffmpeg dist || echo "no ffmpeg in bundle"

# Regenerate the demo assets (requires espeak-ng and ffmpeg on PATH)
node scripts/generate-demo-assets.mjs
```

The `samples/` MP3s are not committed. To reproduce LRCLIB playback locally,
place the three files at the names listed in `src/data/songs.ts`; the generated
`samples/demo/word-sync.mp3` is committed and always works.

---

## 16. File map

```
docker-compose.yml                     one frontend service
frontend/
  Dockerfile / .dockerignore
  index.html
  vite.config.ts                       dev publicDir = ../samples
  vitest.config.ts
  tsconfig.json
  eslint.config.js / .prettierrc
  scripts/generate-demo-assets.mjs
  src/
    main.ts / App.vue
    router/index.ts                    /player/:songId
    api/mockApi.ts                     mock backend boundary
    data/songs.ts                      catalogue
    stores/player.ts                   Pinia state
    composables/useLyricEngine.ts      Lyrica lifecycle + patching
    components/TimingEditor.vue
    views/PlayerView.vue
    services/lyrics/{index,lrclib}.ts
    services/editsStorage.ts
    utils/{time,lyricsFormat,lyricsPatch}.ts
    utils/*.test.ts
    types/{lyrics.ts,lyrica.d.ts}
    styles/main.css
samples/
  demo/word-sync.mp3                    generated, committed
  demo/word-sync.lrc                    enhanced LRC, committed
  *.mp3                                 local-only, ignored
docs/phase-1-report.md                  this report
README.md                               quick start
```

---

## 17. Conclusion

Phase 1 meets the requested player, word-level priority, editor, persistence,
Docker and reporting requirements without adding unapproved dependencies. The
critical integration risks were addressed explicitly: Lyrica's missing types
and lifecycle edge cases are contained in one composable, enhanced LRC is the
preferred format, the reference audio is already CBR so no transcode is needed,
and the production bundle contains no media-processing code. The next phase can
replace `mockApi` with Django endpoints and move timing edits from
`localStorage` to the proposed edit API without changing the player or editor
components.
