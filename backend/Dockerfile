FROM python:3.12-slim

# Development/test image: includes dev requirements so `make test` works inside
# the container. A production image can install only requirements.txt.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN sed -i 's|deb.debian.org|mirror.arvancloud.ir|g' /etc/apt/sources.list.d/debian.sources
# ------------------------------------------------------

# System dependencies: PostgreSQL headers, FFmpeg for audio work, gettext for
# translations, build tools for source distributions. libglib2.0 is required by
# PyQt6, which the optional Sunnify importer pulls in even when used headless.
RUN apt-get update \
    && apt-get install -y --no-install-recommends --fix-missing \
        libpq-dev \
        ffmpeg \
        libglib2.0-0 \
        git \
        gettext \
        build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./

ENV PIP_INDEX_URL=https://mirror-pypi.runflare.com/simple \
    PIP_TRUSTED_HOST=mirror-pypi.runflare.com
# ---------------------------------------------

RUN pip install -r requirements-dev.txt

# Optional: install the Sunnify downloader CLI used by the Spotify importer.
# Build with `docker compose build --build-arg INSTALL_SUNNIFY=true`.
# Its licence is educational-only and imports stay disabled unless
# SPOTIFY_IMPORT_ENABLED is set (dev enables them by default).
ARG INSTALL_SUNNIFY=false
RUN if [ "$INSTALL_SUNNIFY" = "true" ]; then \
        pip install "sunnify-spotify-downloader @ git+https://github.com/sunnypatell/sunnify-spotify-downloader.git"; \
    fi

COPY . .

EXPOSE 8000

CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]