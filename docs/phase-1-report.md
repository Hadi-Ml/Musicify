# Musicify — Phase 1 Technical Report

**Status:** complete (front end only)
**Date:** 8 December 2026
**Scope:** synced lyric player, poster-driven theming, pinned media player,
waveform timeline, lyric text/timing editor, local mock data, Docker Compose
development environment, verification and bundle analysis.

---

## 1. Executive summary

Phase 1 delivers a Vue 3 player that synchronises lyrics to an audio element,
prioritises word-level enhanced LRC, re-syncs after seeking, and exposes an
editor for timings and lyric text with stamping, nudging, direct timestamp
entry, line insertion/deletion and local persistence. The page samples each
track's poster artwork to tint the background, cards, media player and waveform,
and pins a poster-bearing media player above the editor while lyric editing is
active. A licence-clean word-synced demo track is generated and committed; the
three reference tracks are loaded from the local `samples/` directory with
line-synced lyrics from LRCLIB.

Key numbers:

| Metric                         | Result                                            |
| ------------------------------ | ------------------------------------------------- |
| Unit tests                     | 46 passing in 5 files                             |
| Type-check / lint / formatting | clean                                             |
| Production JS                  | 161.00 kB minified, 59.69 kB gzip                 |
| Production CSS                 | 20.55 kB minified, 5.08 kB gzip                   |
| Production HTML                | 0.45 kB, 0.29 kB gzip                             |
| `@ffmpeg/*` in production      | none (not a dependency, no reference in `dist/`)  |
| Browser verification           | Chrome 158.0.8127.36 and Firefox 161.0.1          |
| Container                      | Node 22.23.5 / npm 10.9.9, one `frontend` service |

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
- editable lyric text plus line insertion and deletion, stored with the timings;
- poster extraction, palette sampling and a theme that follows the current
  track across the page, cards, waveform and media player;
- a media player with poster, play/pause/stop, ±10 s, waveform seeking and
  volume, pinned above the editor while editing;
- a canvas waveform generated with native Web Audio (no new dependency);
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
                                            ├─ usePosterTheme.ts
                                            │    ├─ utils/palette.ts (sample + normalise)
                                            │    └─ CSS variables on <html>
                                            ├─ useWaveform.ts
                                            │    └─ utils/waveform.ts (OfflineAudioContext peaks)
                                            ├─ useLyricEngine.ts
                                            │    ├─ Lyrica instance
                                            │    ├─ in-place timing/text patching
                                            │    └─ editsStorage.ts (localStorage v2)
                                            ├─ PosterArt.vue
                                            ├─ MediaPlayer.vue ── WaveformTimeline.vue
                                            └─ TimingEditor.vue
                                                 └─ engine.setLineTime / setLineText /
                                                    addLine / removeLine / seek
```

### Data flow

1. `PlayerView` watches `route.params.songId` and calls `store.load()`.
2. `mockApi.loadSong()` returns `{ ...SongDefinition, audioUrl, posterUrl, lyrics }`.
   Lyrics are either the bundled demo file or the result of the provider chain;
   the poster URL is resolved from the song's `posterFile`.
3. The store owns song metadata, playback snapshots, waveform peaks, theme epoch,
   editor rows and dirty state. It does **not** own the Lyrica instance.
4. `useLyricEngine` creates exactly one Lyrica instance for the current
   `(audio, container, lyrics)` triple. It applies a saved snapshot once, then
   patches the live timestamp/line arrays on every edit.
5. `TimingEditor` renders rows derived from `Lyrica.getData()` and emits edits
   back to the engine.
6. The engine writes accepted edits to `localStorage`, updates the DOM
   `data-time` attributes, and rebuilds lyric nodes after text/structural edits,
   so click-to-seek and the running sync loop both see the new lyrics without a
   re-instantiation.
7. `usePosterTheme` loads the poster, samples it on a small canvas and writes
   contrast-safe CSS variables to `<html>`; `useWaveform` decodes the audio into
   peaks. Both feed the media player and the rest of the page.

The Pinia store is deliberately instance-free so Lyrica's non-serialisable DOM
and audio references never enter devtools state.

---

## 4. Requirement traceability

| Requirement                                | Implementation                                                                           |
| ------------------------------------------ | ---------------------------------------------------------------------------------------- |
| Vue 3 Composition API, Vite, Pinia, Router | `frontend/`, `<script setup lang="ts">`, `src/stores/player.ts`, `src/router`            |
| Single route `/player/:songId`             | `src/router/index.ts`; `/` and unknown paths redirect to the default song                |
| Mock API, hard-coded lyrics + audio URL    | `src/api/mockApi.ts`, `src/data/songs.ts`; `VITE_MEDIA_BASE_URL` override                |
| Mature lyric library, no custom sync loop  | Lyrica 1.0.9 provides parsing, 10 ms sync, scroll and click-to-seek                      |
| Line-level sync + re-sync after seek       | Lyrica's `seeked` handler and timestamp search; verified at 20 s and 2:00                |
| Word-level enhanced LRC as priority        | Format detection ranks enhanced above line/plain; demo exercises 29 word timings         |
| Tap-to-stamp                               | Per-row `Stamp` button and `Space` for the selected row                                  |
| Nudge buttons                              | ±10 ms and ±100 ms per row                                                               |
| Numeric timestamp input                    | `mm:ss.cc` (also accepts `[mm:ss.xx]`, `mm:ss:cc`); invalid input is rejected            |
| Editable lyric text + line add/remove      | Inline text inputs, insert-after and delete controls, `+ Add line` footer                |
| Live reflection                            | `getData().times`/`lines` are patched in place, so Lyrica's interval sees it immediately |
| `localStorage` persistence                 | `musicify:edits:v2:<songId>` full snapshot; legacy v1 timing-only edits still load       |
| Poster-driven theme                        | `usePosterTheme` + `utils/palette.ts` publish `--accent`, `--bg`, `--poster-image`, …    |
| Blurred poster backdrop + placeholder      | Full-page blurred backdrop; `PosterArt.vue` frame/placeholder over the glow              |
| Pinned media player                        | `MediaPlayer.vue` with poster, transport, clocks, volume; sticky while editing           |
| Waveform timeline                          | Native Web Audio peaks rendered to canvas; poster-tinted progress and seek               |
| No drag marker                             | No drag UI is rendered                                                                   |
| Docker Compose, one frontend service       | `docker-compose.yml` + `frontend/Dockerfile`; no database/backend services               |
| No UI library                              | hand-written scoped CSS, no component framework                                          |
| TypeScript                                 | strict `vue-tsc`, local typings for Lyrica                                               |
| ESLint / Prettier / Vitest                 | configured and clean                                                                     |
| No unapproved dependencies                 | Vue, Router, Pinia, Lyrica + approved dev tooling only                                   |
| No `@ffmpeg/*` in production bundle        | verified; ffmpeg was used only offline to generate the demo MP3                          |
| English technical report                   | this document                                                                            |

---

## 5. Library evaluation

The lyric-player decision was the only significant third-party risk. Both
candidates would remove the need for a custom parser and scroll loop, but they
differ fundamentally in how they tick.

| Criterion                | `lyrica@1.0.9`                                                 | `lrc-audio-player@0.2.3`                      |
| ------------------------ | -------------------------------------------------------------- | --------------------------------------------- |
| Sync mechanism           | Own 10 ms `setInterval`, re-indexes after `seeked`             | Native `timeupdate` only (~4 Hz in Chrome)    |
| Enhanced LRC word timing | Yes (`isAdvanced` + `doAdvanced`, word-level DOM highlighting) | No word-level renderer                        |
| Auto-scroll              | Yes, centred active line, wheel/touch pause/resume             | No built-in scroll engine                     |
| Click-to-seek            | Yes (`.lyric` `data-time`)                                     | Not built in                                  |
| Renderer / styling hooks | `.lyric`, `.passed`, `.active`, per-word `<p>` elements        | Minimal markup                                |
| TypeScript declarations  | None in 1.0.9 (local `src/types/lyrica.d.ts` added)            | No                                            |
| Maintenance surface      | Small but unmaintained; no `destroy()`                         | Small; sync delegated to `timeupdate`         |
| Decision                 | **Selected**                                                   | Rejected: 4 Hz updates and no renderer/scroll |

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
- **text editing** — every row has an inline text input. Committing the value
  updates the live lyric (and, for enhanced LRC, splits the new text across the
  existing word slots so word timestamps stay valid);
- **insert / delete** — the `＋` button inserts a line after the row at the
  playhead (rejected when there is no millisecond gap), the `×` button deletes
  the row, and `+ Add line` appends one. At least one line is kept;
- **seek** — the arrow button calls Lyrica's `goTo({ index })`, which seeks to
  the line start plus Lyrica's 0.2 s click offset;
- **reset** — confirms, restores the original parsed text and timings and clears
  the stored edit.

Selection is independent of playback, so the user can stamp the next line while
the previous one plays. Clicking a row does not seek; the seek button is
explicit.

### 7.2 Data model and patch semantics

`buildEditorLines()` projects `getData()` into:

```ts
interface EditorLine {
  index: number;
  startMs: number;
  endMs: number;
  originalStartMs: number;
  text: string;
  wordCount: number;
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

Storage key: `musicify:edits:v2:<songId>`.

```ts
interface SavedEditsV2 {
  version: 2;
  format: "lrc" | "enhanced-lrc";
  lines: Array<string | string[]>;
  linesCounts: number[];
  times: number[];
  savedAt: number;
}
```

The v2 snapshot stores the complete parsed structure, so text edits and
inserted/deleted lines survive a reload. On load, edits are applied only if:

- the format matches the parsed format;
- the line counts match the timestamp blocks;
- every timestamp is a finite non-negative number and the array is non-decreasing;
- every word line has at least one word slot.

A legacy `musicify:edits:v1:<songId>` record (timing array only) is still read
when no v2 record exists and the length matches, then upgraded on the next edit.
This prevents stale edits from a changed lyric source from corrupting the
player. A failed check silently falls back to the provider's lyrics. The LRCLIB
cache is separate (`musicify:lrclib:v1:<artist>::<track>`, 7-day TTL) so a lyric
refresh can invalidate both independently. “Refresh lyrics” confirms when local
edits exist, then clears the cache and saved edits for that song.

### 7.5 Editor limitations

- Edits are local only; there is no export/upload path in Phase 1.
- Word-level timing edits move the whole line block; individual word timings are
  not editable. Text edits are redistributed across the existing word slots.
- There is no undo history or multi-song diff view.
- The v2 schema stores the full structure, so a provider change still resets
  user edits unless the lengths and format align; the legacy v1 timing-only
  record remains readable.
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

| File             | Bytes      | ID3v2 bytes | MPEG frames | Frame sizes (count)        | Bitrate  | Xing/Info/VBRI  |
| ---------------- | ---------- | ----------- | ----------- | -------------------------- | -------- | --------------- |
| WONDERLAND       | 8,176,993  | 280,700     | 7,557       | 1045 (6,785), 1044 (772)   | 320 kbps | none            |
| Kingdom Of Cards | 10,622,128 | 155,386     | 10,017      | 1045 (8,994), 1044 (1,023) | 320 kbps | none            |
| Said Done        | 8,350,330  | 153,107     | 7,845       | 1045 (7,043), 1044 (802)   | 320 kbps | none            |
| Generated demo   | 847,038    | 45          | 1,351       | 627 (1,267), 626 (84)      | 192 kbps | LAME "Info" tag |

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

| Asset                | Raw       | Gzip     |
| -------------------- | --------- | -------- |
| `assets/index-*.js`  | 161.07 kB | 59.71 kB |
| `assets/index-*.css` | 20.55 kB  | 5.08 kB  |
| `index.html`         | 0.45 kB   | 0.29 kB  |
| **Total**            | 182.07 kB | 65.08 kB |

- 53 modules transformed; Lyrica and Vue are bundled into the single JS chunk.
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

| Check                  | Result                         |
| ---------------------- | ------------------------------ |
| `npm run typecheck`    | clean                          |
| `npm test`             | 46 tests, 5 files, all passing |
| `npm run lint`         | clean                          |
| `npx prettier --check` | clean                          |
| `npm run build`        | successful, sizes above        |

Test coverage:

- `time.test.ts` — timestamp format/parse variants, negative/NaN handling,
  clamping, transport clock.
- `lyricsFormat.test.ts` — enhanced/line/plain detection, mixed-file fallback,
  metadata and empty timed lines, normalisation, word-tag stripping, candidate
  ranking.
- `lyricsPatch.test.ts` — editor projection, line-level clamping, word block
  rigid shift, overlap rejection, saved-timing validation, in-place mutation
  preserving the array reference, text redistribution across word slots, line
  insert/delete, full-snapshot round-trip.
- `palette.test.ts` — RGB/HSL conversion, hue hashing, dominant-hue extraction,
  greyscale fallback, CSS variable mapping.
- `waveform.test.ts` — bucket normalisation, silence handling, default bucket
  count, resampling and empty input.

### 12.2 Browser verification (authoritative)

Headless Chrome 158.0.8127.36 (CDP) and headless Firefox 161.0.1 (Marionette)
were driven against the Docker-hosted dev server. Autoplay flags/prefs were
enabled only for the test harness; the application still respects browser
autoplay policy.

| Scenario                         | Chrome                                                       | Firefox                                |
| -------------------------------- | ------------------------------------------------------------ | -------------------------------------- |
| Demo loads 4 lines / 29 words    | pass; badges “Word-synced …”, “Local demo”                   | pass; duration 35.23 s, readyState 4   |
| Playback highlights line + words | pass                                                         | pass; 2 active words at 3.65 s         |
| Seek to 20 s while playing       | line 3 + 4 words                                             | line 3 + 4 words, 2 passed lines       |
| Paused seek to 4 s               | first line active                                            | first line active                      |
| Editor rows                      | 4 (demo), 69 (WONDERLAND)                                    | 4 (demo)                               |
| Numeric entry                    | 00:02.00 stored and reflected live                           | —                                      |
| Stamp                            | selected line updates, selection advances                    | line 2 stamped at 10.88 s              |
| Nudge                            | +100 ms reflected in input/DOM/storage                       | 9.50 → 9.60 s, stored 9600 ms          |
| Reset                            | input 09.60 → 09.50, `data-time` 9500, storage removed       | stored edits cleared                   |
| Persistence after reload         | edited row and 29 words restored                             | —                                      |
| SPA song switching               | demo → Kingdom (38 lines) → demo (4 lines), no duplicate DOM | —                                      |
| Missing song                     | “Song not found” state                                       | —                                      |
| Unknown path                     | redirects to `/player/wonderland`                            | —                                      |
| WONDERLAND via LRCLIB            | 69 lines, LRCLIB badge, seek 2:00 correct                    | 69 lines, no warning, duration 197.333 |
| Console exceptions               | none after the Lyrica workarounds                            | none observed                          |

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
3. **Phase 1 edits were local-only.** Phase 2.5 now stores edits server-side as a
   per-user overlay with ETag conflict handling, and supports `.lrc` upload and
   download with embedded lyrics; see `docs/phase-2-report.md` §10.
4. **Word blocks move rigidly.** Per-word editing is out of scope.
5. **Lyrica is unmaintained and untyped.** Local typings and two documented
   workarounds isolate the risk. A future upgrade should re-run the browser
   checks; a replacement renderer can be swapped behind `useLyricEngine`.
6. **Saved snapshots are tied to the parsed structure.** A provider change (or
   a lyric refresh) invalidates them safely when line/word counts do not align;
   the legacy v1 timing-only record remains readable.
7. **No Safari verification.** CSS mask/backdrop-filter, canvas colour sampling
   and `AbortSignal` APIs are the areas to check first.
8. **Mobile layout is responsive but was not interaction-tested on physical
   devices.** The editor row actions wrap to a second line below 760 px.
9. **Refresh semantics.** “Refresh lyrics” intentionally discards local lyric
   text and timings (with confirmation); users cannot merge refreshed lyrics with
   old edits.
10. **No service worker/offline mode.** Only the LRCLIB response, lyric snapshot
    and waveform peak cache (in memory) are stored.
11. **Refreshing lyrics replaces the audio element.** Playback stops and returns
    to 0:00; the local edits are also discarded after confirmation. This keeps
    the Lyrica lifecycle deterministic and avoids stale sync state.
12. **Waveform decoding fetches the whole audio file.** Peaks are computed once
    per URL and cached in memory; a very large file still costs one full download
    (separate from the streaming `<audio>` request) and a low-rate decode. A
    failure only removes the waveform, never playback.
13. **Theme extraction needs canvas access.** If the poster is cross-origin
    without CORS or the canvas is unavailable, the stable hash fallback palette
    is used and the poster image is still displayed.

---

## 14. Proposed Phase 2 API surface

The mock API was designed to make the switch mechanical. A Django backend can
expose:

| Endpoint                         | Method | Response / purpose                                                                    |
| -------------------------------- | ------ | ------------------------------------------------------------------------------------- |
| `/api/songs`                     | GET    | `SongDefinition[]` catalogue                                                          |
| `/api/songs/{id}`                | GET    | metadata + audio URL + lyric summary                                                  |
| `/api/songs/{id}/lyrics`         | GET    | `{ content, format, provider, wordTimed }` (enhanced LRC preferred)                   |
| `/api/songs/{id}/lyrics/refresh` | POST   | invalidate server/provider cache, return new lyrics                                   |
| `/api/songs/{id}/audio`          | GET    | audio stream with `Accept-Ranges`/`Content-Range`                                     |
| `/api/songs/{id}/timing-edits`   | GET    | current user's full lyric snapshot `{ format, lines, linesCounts, times, updatedAt }` |
| `/api/songs/{id}/timing-edits`   | PUT    | replace the snapshot after server-side validation                                     |

The front end already speaks in these shapes (`ResolvedSong`, `ResolvedLyrics`,
`SavedEditsV2`). Authentication and per-user storage are deliberately deferred;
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

# Extract embedded art from the local reference MP3s into samples/covers/
npm run covers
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
  scripts/extract-covers.mjs           npm run covers: MP3 art → samples/covers
  src/
    main.ts / App.vue
    router/index.ts                    /player/:songId
    api/mockApi.ts                     mock backend boundary (audio + poster URLs)
    data/songs.ts                      catalogue (+ posterFile)
    stores/player.ts                   Pinia state (+ waveform/theme/volume)
    composables/useLyricEngine.ts      Lyrica lifecycle + timing/text patching
    composables/usePosterTheme.ts      poster sampling → CSS variables
    composables/useWaveform.ts         audio decode → peak cache
    components/TimingEditor.vue        timings, lyric text, add/delete line
    components/MediaPlayer.vue         poster, transport, volume, pinning
    components/PosterArt.vue           frame/placeholder over blurred glow
    components/WaveformTimeline.vue    canvas waveform + seek
    views/PlayerView.vue
    services/lyrics/{index,lrclib}.ts
    services/editsStorage.ts           v2 full snapshot + v1 fallback
    utils/{time,lyricsFormat,lyricsPatch,palette,waveform}.ts
    utils/*.test.ts
    types/{lyrics.ts,lyrica.d.ts}
    styles/main.css                    poster-driven theme variables
samples/
  demo/word-sync.mp3                    generated, committed
  demo/word-sync.lrc                    enhanced LRC, committed
  demo/cover.svg                        original demo artwork, committed
  covers/*.jpg                          extracted art, local-only, ignored
  *.mp3                                 local-only, ignored
docs/phase-1-report.md                  this report
README.md                               quick start
```

---

## 17. Poster theming, media player and lyric editing

This section covers the Phase 1.1 extension layered on top of the original
player without adding dependencies.

### 17.1 Artwork sources

- The generated demo ships an original, licence-clean SVG at
  `samples/demo/cover.svg` (committed).
- `frontend/scripts/extract-covers.mjs` (exposed as `npm run covers`) walks the
  local MP3 ID3 tags, finds the embedded JPEG/PNG picture and writes it to
  `samples/covers/<song>.jpg`. Both the script and those extracted files stay
  local: `samples/*` is git-ignored except `samples/demo/`.
- `SongDefinition.posterFile` is turned into `posterUrl` by `mockApi` (honouring
  `VITE_MEDIA_BASE_URL`), so the same mechanism works when a backend serves
  artwork later.

### 17.2 Palette extraction and theming

`frontend/src/utils/palette.ts` is pure and unit-tested:

1. `usePosterTheme` loads the poster and draws it into a 56×56 canvas.
2. `extractPalette` converts pixels to HSL, discards near-grey/near-black/white
   pixels, quantises the remaining hues and averages the dominant bucket
   (weighted by saturation and a mid-lightness bias).
3. `buildPalette` clamps the result to a palette that keeps text readable on the
   dark UI: accent, strong accent, deep accent, secondary accent, soft/faint
   translucent fills, poster glow and a matching background.
4. `themeToCssVars` maps the palette to CSS custom properties and
   `usePosterTheme` writes them to `document.documentElement`, including
   `--poster-image`. It bumps the store's `themeEpoch`, which is passed to the
   canvas so the waveform redraws with the new colours.
5. When the image fails to load or canvas access is blocked, the palette falls
   back to a deterministic hue hashed from the song id, so every track still has
   a stable identity colour.

CSS uses those variables throughout (`--accent`, `--accent-rgb`, `--accent-2`,
`--accent-deep`, `--bg`, …), replacing the previous hardcoded purple/cyan
values. The full-page backdrop is a fixed, blurred copy of the poster under a
veil; `PosterArt.vue` renders a crisp frame (or an initials placeholder) over a
blurred glow so the artwork reads even when the image is missing.

The backdrop uses `z-index: -1` inside the app-shell stacking context. This is
deliberate: as a positioned `z-index: 0` element it would paint above
non-positioned flow content (song nav, editor, footer) and hide them.

### 17.3 Media player and waveform

`MediaPlayer.vue` renders the poster, title/artist, −10 s / play-pause / +10 s /
stop, elapsed and total clocks, mute and a volume slider. It is always visible
and becomes `position: sticky` with an accent ring while the lyric editor is
open, so transport controls stay reachable while editing. The lyrics card is
hidden (not unmounted) in edit mode and the editor takes its place.

`WaveformTimeline.vue` is a canvas inside the media player:

- `useWaveform` fetches the current audio and decodes it with
  `OfflineAudioContext(1, 1, 8000)` + `decodeAudioData`, then `computePeaks`
  reduces the first channel to 1,024 normalised peaks. Results are cached by URL;
  a decode failure sets a non-blocking `error` state.
- The canvas resamples peaks to the pixel width, draws upcoming bars at 20 %
  accent, clips the played portion to an accent→accent-2 gradient, and draws a
  playhead. While decoding it shows a pulse overlay; on failure it shows
  “Waveform unavailable” but playback still works.
- Pointer drag seeks continuously; the canvas is a keyboard `slider`
  (arrows ±5 s, PageUp/PageDown ±15 s, Home/End). `themeKey` forces a redraw
  after a palette change.

### 17.4 Lyric text and structural edits

`frontend/src/utils/lyricsPatch.ts` gained:

- `updateLineText` — for line-level lyrics it replaces `lines[index]`; for
  enhanced LRC it calls `splitIntoWordSlots(text, wordCount)` so the new text is
  rendered in the same number of `<p>` slots and the existing word timestamps
  remain valid.
- `insertLine` / `removeLine` — insert or delete a line (and its complete word
  block), keep `times`/`linesCounts` consistent, reject a deletion of the final
  line, and reject an insertion that has no millisecond gap.
- `applySnapshotInPlace` / `cloneSnapshot` / `validateSnapshot` — validate and
  restore the complete lyric structure while preserving the `times` array
  reference Lyrica's sync loop captured.
- `renderLyricsDom` / `paintActiveLine` — rebuild the lyric nodes after a text
  or structural edit without recreating the Lyrica instance or clearing the
  container permanently.

The engine persists a full v2 snapshot after every accepted edit, rebuilds the
editor rows, rescans the Lyrica index after line insertion/deletion (a synthetic
`seeked` event), and keeps the active line painted. `Reset lyrics` restores the
original snapshot and removes the stored record.

### 17.5 Extension verification

- `npm run typecheck`, `npm run lint` and `prettier --check` are clean.
- `npm test`: 46 tests in 5 files (new `palette.test.ts` and `waveform.test.ts`,
  expanded `lyricsPatch.test.ts` for text, line insert/delete and snapshot
  round-trips).
- `npm run build`: 53 modules, JS 161.07 kB (59.71 kB gzip), CSS 20.55 kB
  (5.08 kB gzip).
- Headless Chrome checks drove the real UI: opening the editor hides the lyrics
  card and pins the media player; editing text updates the live lyric; adding a
  line grows both editor and lyric DOM; deleting it restores the previous line;
  reloading restores the v2 snapshot; reset returns the original four lines and
  clears `localStorage`. The poster palette and waveform colours changed when
  switching between the demo (cyan/violet) and WONDERLAND (blue/violet).

---

## 18. Conclusion

Phase 1 meets the requested player, word-level priority, lyric text/timing
editor, poster-driven theming, pinned media player, waveform, persistence,
Docker and reporting requirements without adding unapproved dependencies. The
critical integration risks were addressed explicitly: Lyrica's missing types
and lifecycle edge cases are contained in one composable, enhanced LRC is the
preferred format, the reference audio is already CBR so no transcode is needed,
palette/waveform logic is dependency-free and unit-tested, and the production
bundle contains no media-processing code. The next phase can replace `mockApi`
with Django endpoints and move edits from `localStorage` to the proposed edit
API without changing the player or editor components.
