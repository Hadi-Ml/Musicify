# Musicify frontend

Vue 3 + TypeScript SPA for the Musicify lyric player. It talks to the Django API in
`../backend` over `/api` (Vite proxies it in development) and streams media through
signed query tokens where `<audio>` and `<img>` cannot send headers.

## Requirements

- Node.js 20+ and npm
- The backend API running on `http://localhost:8000` (or set `VITE_PROXY_TARGET`)
- Optional: Docker Compose from the repository root

## Environment

Copy `.env.example` to `.env` and adjust as needed.

| Variable                         | Purpose                                                                               |
| -------------------------------- | ------------------------------------------------------------------------------------- |
| `VITE_API_BASE_URL`              | Absolute API origin. Leave empty to use `/api` with the dev proxy.                    |
| `VITE_PROXY_TARGET`              | Dev-server proxy target for `/api`. Docker uses `http://web:8000`.                    |
| `VITE_GOOGLE_CLIENT_ID`          | Google Identity Services web client ID. Must match `GOOGLE_CLIENT_ID` on the backend. |
| `VITE_GITHUB_CLIENT_ID`          | GitHub OAuth app client ID. Must match `GITHUB_CLIENT_ID` on the backend.             |
| `VITE_GITHUB_OAUTH_CALLBACK_URL` | Callback registered on the GitHub OAuth app. Defaults to the current origin.          |

Google sign-in uses the GIS `id_token`, which is posted to `POST /api/auth/google/`.
GitHub sign-in redirects to `VITE_GITHUB_OAUTH_CALLBACK_URL` and posts the returned
code to `POST /api/auth/github/`; the backend uses `GITHUB_OAUTH_CALLBACK_URL`.

## Scripts

```bash
npm ci           # install locked dependencies
npm run dev      # Vite dev server on http://localhost:5173
npm run typecheck
npm run test     # Vitest unit tests
npm run lint
npm run build    # type-check + production bundle in dist/
npm run preview  # serve the production build
```

## Routes

| Path              | Access     | Description                                                                  |
| ----------------- | ---------- | ---------------------------------------------------------------------------- |
| `/`               | Public     | Public catalogue with search, genre categories and in-place playback.        |
| `/about`          | Public     | Project overview, stack and repository link.                                 |
| `/login`          | Guest only | Email/password plus Google sign-in.                                          |
| `/register`       | Guest only | Account creation plus Google sign-in.                                        |
| `/library`        | Signed in  | Only the signed-in listener's saved tracks; upload/import and lyric actions. |
| `/profile`        | Signed in  | Display name, password change, account metadata and sign-out.                |
| `/player/:songId` | Signed in  | Full player, synced lyrics, queue and timing editor.                         |
| `/listen/:token`  | Public     | Standalone read-only share page.                                             |
| `/share/:token`   | Public     | SPA alias for the Django-rendered share card.                                |

The router waits for `auth.bootstrap()` before deciding. Public routes never call
the authenticated API; the player bar restores its queue and volume from
`localStorage` and starts paused after a reload.

## Persistent player

`GlobalPlayer.vue` owns the single `<audio>` element and remains mounted across
route changes. `stores/player.ts` keeps the queue, current track, volume, mute,
shuffle and repeat state in `localStorage` under `musicify:player:v1`. The bar is
visible on every authenticated page, expands on small screens, and exposes the
current track through an `aria-live` status region.

## Project layout

```
src/
  api/client.ts       typed fetch client with JWT attach + 401 refresh
  components/         player, poster art, social buttons, footer, panels
  composables/        lyric engine, poster palette, media session
  router/             routes and auth guard
  stores/             auth, library, public catalogue, player
  styles/main.css     dark theme and all component styles
  utils/              LRC parsing, player storage, exports
  views/              home, library, player, profile, about, auth, share
```
