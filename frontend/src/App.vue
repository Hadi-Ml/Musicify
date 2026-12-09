<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router'
</script>

<template>
  <div class="app-shell">
    <header class="site-header">
      <RouterLink class="brand" to="/player/wonderland">
        <span class="brand__mark" aria-hidden="true">M</span>
        <span class="brand__text">
          Musicify
          <small>lyric player</small>
        </span>
      </RouterLink>

      <div class="site-header__meta">
        <span class="phase-pill">Phase 1</span>
        <span class="site-header__note">Vue 3 · Pinia · Lyrica</span>
      </div>
    </header>

    <main class="site-main">
      <RouterView />
    </main>

    <footer class="site-footer">
      <span>Front-end prototype · mock API + LRCLIB · no Django integration yet.</span>
      <span>Local MP3 samples are dev-only and are not committed to the repository.</span>
    </footer>
  </div>
</template>
