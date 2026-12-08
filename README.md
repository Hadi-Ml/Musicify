# Musicify

Lyric-synchronisation platform: upload MP3/WAV files or link Spotify tracks, get
synchronised lyrics (provider or Whisper fallback), fine-tune timestamps in a
browser editor, and share a public player page with real-time synced lyrics.

This repository currently contains **Phase 2: backend foundation** — Django REST
API, database models/migrations, Docker Compose, and authentication including
Google OAuth.

## Stack

| Layer | Technology |
|---|---|
| API | Django 5.2 LTS + Django REST Framework |
| Database | PostgreSQL 16 |
| Async | Celery 5 + Celery Beat, Redis 7 |
| Auth | django-allauth, dj-rest-auth, SimpleJWT, Google OAuth 2.0 |
| Frontend (Phase 1) | Vue 3 + Vite + Pinia (sibling `frontend/` project) |

## Layout

```
.
├── backend/
│   ├── config/            # settings (base/dev/test), URLs, Celery, WSGI/ASGI
│   ├── apps/
│   │   ├── accounts/      # Account + proxies, tokens, auth endpoints/adapters
│   │   ├── catalog/       # Song, Artist, AudioFile, ShareLink
│   │   ├── core/          # UUID base, Notification, AuditLog, health check
│   │   ├── lyrics/        # Lyrics versions, TranscriptionJob
│   │   ├── moderation/    # Report, ModerationAction
│   │   └── analytics/     # ViewEvent, Recommendation
│   ├── tests/             # pytest-django suite
│   ├── Dockerfile
│   └── requirements*.txt
├── docker-compose.yml
├── Makefile
└── .env.example
```

## Quick start (Docker)

1. Copy the environment template and fill in secrets:

   ```bash
   cp .env.example .env
   ```

   At minimum set `DJANGO_SECRET_KEY` and, for Google sign-in,
   `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.

2. Build and start everything:

   ```bash
   make up        # docker compose up -d --build
   ```

3. Apply migrations and create an administrator:

   ```bash
   make migrate
   make createsuperuser
   ```

4. Check the service:

   ```bash
   curl http://localhost:8000/api/health/
   ```

The API is served at `http://localhost:8000`, Django admin at
`http://localhost:8000/admin/`, and the Vite frontend is expected at
`http://localhost:5173` (allowed by CORS).

`make` is optional; each target is a thin wrapper around `docker compose`:

| Target | Command |
|---|---|
| `make up` | `docker compose up -d --build` |
| `make down` | `docker compose down` |
| `make logs` | tail web/celery logs |
| `make migrate` | run migrations in the web container |
| `make makemigrations` | create migrations |
| `make test` | run the pytest suite |
| `make shell` | Django shell |
| `make createsuperuser` | create an admin account |

## Google OAuth setup

1. In **Google Cloud Console → APIs & Services → Credentials**, create an
   **OAuth 2.0 Client ID** of type *Web application*.
2. Add the authorised JavaScript origin `http://localhost:5173`.
3. Add the authorised redirect URI `http://localhost:5173/auth/google/callback`
   (used only by the optional authorization-code flow).
4. Put the client ID and secret into `.env`:
   `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`.

The SPA signs in with **Google Identity Services** and posts the returned
credential to the API:

```http
POST /api/auth/google/
Content-Type: application/json

{ "id_token": "<google-credential>" }
```

`access_token` and `code` are also accepted; the response is the same JWT pair
as a normal login. Google sign-ups are created as active, verified accounts with
the display name taken from the Google profile.

## Authentication flow

* `POST /api/auth/registration/` — email + display name + password. With
  mandatory email verification the account starts as
  `pending_verification`; an email is sent (console backend in development).
* `POST /api/auth/registration/verify-email/` — `{"key": "..."}` from the email.
  Activates the account and marks the verification token consumed.
* `POST /api/auth/login/` — `{"email", "password"}` → access + refresh JWTs.
* `POST /api/auth/token/refresh/` — rotates the refresh token (old one is
  blacklisted and marked revoked in `RefreshToken`).
* `POST /api/auth/logout/` — blacklists the refresh token (send it in the body).
* `GET /api/auth/user/` — current account profile (Bearer token required).
* Password reset/change endpoints come from dj-rest-auth under `/api/auth/`.
* Five failed logins lock the account for 15 minutes
  (`MAX_FAILED_LOGIN_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES`).

Tokens are returned in the JSON body (no auth cookies), suitable for the Vue
SPA. DRF scoped throttles protect login/registration/Google endpoints.

## Data-model notes

* Every table uses a **UUID v4** primary key and timezone-aware timestamps.
* `Account` is a single table with a `role` discriminator; `RegisteredUser` and
  `Admin` are **proxy models** with role-filtered managers.
* `Song` ↔ `AudioFile` is **1 : 0..1**: Spotify-link songs have no audio file.
  The same-table constraint (`source_type` ↔ `spotify_track_url`) is enforced in
  PostgreSQL; the cross-table invariant is validated in `AudioFile.clean()` and
  the upload service (a DB `CHECK` cannot reference another table).
* `Lyrics` is **append-only**; `create_lyrics_version()` allocates the next
  version and enforces a single active version per song via a partial unique
  constraint (`unique_active_lyrics_per_song`).
* `Song.view_count` is **derived** (`COUNT(ViewEvent)`), never stored. Use
  `Song.objects.with_view_count()` for lists or `song.view_count`.
* Removing a song through `apps.catalog.services.remove_song()` marks it
  removed, revokes all share links, writes a `ModerationAction`, an `AuditLog`
  and a `Notification`; a signal guarantees link revocation as a safety net.
* Reporting your own song is rejected in the service layer.

## Local development without Docker

Docker is the supported path, but the test suite and a SQLite fallback run
natively:

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows
pip install -r backend/requirements-dev.txt

cd backend
pytest
```

To boot the dev server against SQLite:

```bash
cd backend
$env:DATABASE_URL="sqlite:///db.sqlite3"
$env:DJANGO_SETTINGS_MODULE="config.settings.dev"
python manage.py migrate
python manage.py runserver
```

## Tests

```bash
make test                 # inside Docker
# or, from backend/ with the venv active:
pytest
```

The suite covers UUID/proxy-model behaviour, DB constraints, lyrics versioning,
derived view counts, song removal side-effects, reporting rules, registration
and email verification, JWT login/refresh/logout, lockout, and Google sign-in
(provider mocked).
