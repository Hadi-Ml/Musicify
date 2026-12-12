<script setup lang="ts">
import { RouterLink } from 'vue-router'

import { useHomeLink } from '@/composables/useHomeLink'

const year = new Date().getFullYear()
const githubUrl = 'https://github.com/Hadi-Ml/Musicify'
const logoMark = `${import.meta.env.BASE_URL}brand/musicify-mark.png?v=2`
const goHome = useHomeLink()
</script>

<template>
  <footer class="site-footer">
    <div class="site-footer__brand">
      <RouterLink class="site-footer__mark" to="/" aria-label="Musicify home" @click="goHome">
        <img :src="logoMark" alt="" width="30" height="30" />
      </RouterLink>
      <div>
        <strong>Musicify</strong>
        <p>A lyric-first player for the music you keep.</p>
      </div>
    </div>

    <nav class="site-footer__links" aria-label="Footer">
      <RouterLink to="/" class="site-footer__link" @click="goHome">Home</RouterLink>
      <RouterLink to="/about" class="site-footer__link">About</RouterLink>
      <a
        class="site-footer__link site-footer__github"
        :href="githubUrl"
        target="_blank"
        rel="noopener noreferrer"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path
            d="M12 2a10 10 0 0 0-3.16 19.5c.5.09.68-.22.68-.48v-1.7c-2.78.6-3.37-1.34-3.37-1.34-.45-1.16-1.11-1.47-1.11-1.47-.91-.62.07-.61.07-.61 1 .07 1.53 1.03 1.53 1.03.9 1.53 2.34 1.09 2.91.83.09-.65.35-1.09.63-1.34-2.22-.25-4.56-1.11-4.56-4.94 0-1.09.39-1.98 1.03-2.68-.1-.25-.45-1.27.1-2.64 0 0 .84-.27 2.75 1.02a9.6 9.6 0 0 1 5 0c1.91-1.29 2.75-1.02 2.75-1.02.55 1.37.2 2.39.1 2.64.64.7 1.03 1.59 1.03 2.68 0 3.84-2.35 4.69-4.58 4.94.36.31.68.92.68 1.85v2.74c0 .27.18.58.69.48A10 10 0 0 0 12 2Z"
          />
        </svg>
        <span>GitHub</span>
      </a>
    </nav>

    <div class="site-footer__meta">
      <span>© {{ year }} Musicify</span>
      <span>Audio stays on your server.</span>
    </div>
  </footer>
</template>
