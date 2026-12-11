<script setup lang="ts">
import { RouterLink } from 'vue-router'
</script>

<template>
  <section class="about-view">
    <header class="library-hero">
      <p class="track-header__eyebrow">About</p>
      <h1>Musicify keeps the words close to the music.</h1>
      <p class="muted">
        A small, self-hosted music player built around synchronized lyrics. Upload your own audio,
        match it with word-level timing, and share a read-only link when you want someone else to
        listen.
      </p>
    </header>

    <div class="about-grid">
      <article class="player-card about-card">
        <h2>What it does</h2>
        <ul class="about-list">
          <li>
            Streams audio from the Django API with range requests and a persistent player bar.
          </li>
          <li>Shows line-level LRC or word-synced enhanced LRC while the track plays.</li>
          <li>
            Lets every listener keep private lyric edits without changing the shared recording.
          </li>
          <li>Exports the track as MP3 plus a matching LRC, or as a private share link.</li>
        </ul>
      </article>

      <article class="player-card about-card">
        <h2>Built with</h2>
        <dl class="about-stack">
          <div>
            <dt>Frontend</dt>
            <dd>Vue 3, TypeScript, Vite, Pinia, Vue Router</dd>
          </div>
          <div>
            <dt>Backend</dt>
            <dd>Django 5, Django REST Framework, SimpleJWT, Celery</dd>
          </div>
          <div>
            <dt>Storage</dt>
            <dd>PostgreSQL, Redis, local media blobs</dd>
          </div>
        </dl>
        <p class="muted">
          No third-party music service is required to listen. Imports are optional and run through
          the server-side worker.
        </p>
      </article>

      <article class="player-card about-card about-card--wide">
        <h2>Open source</h2>
        <p class="muted">
          Musicify is a university software-engineering project. The source, migrations and tests
          live in the public repository.
        </p>
        <div class="about-actions">
          <a
            class="button button--primary"
            href="https://github.com/Hadi-Ml/Musicify"
            target="_blank"
            rel="noopener noreferrer"
          >
            View the repository
          </a>
          <RouterLink class="button button--ghost" to="/">Browse the catalogue</RouterLink>
        </div>
      </article>
    </div>
  </section>
</template>
