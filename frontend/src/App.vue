<script setup lang="ts">
import { computed } from 'vue'
import { storeToRefs } from 'pinia'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

import GlobalPlayer from '@/components/GlobalPlayer.vue'
import SiteFooter from '@/components/SiteFooter.vue'
import { useHomeLink } from '@/composables/useHomeLink'
import { usePosterTheme } from '@/composables/usePosterTheme'
import { useAuthStore } from '@/stores/auth'
import { usePlayerStore } from '@/stores/player'

const auth = useAuthStore()
const player = usePlayerStore()
const router = useRouter()
const route = useRoute()
const goHome = useHomeLink()
const { song: currentSong } = storeToRefs(player)

// The whole site borrows the playing track's palette, not just the full player
// page. When no track is loaded the composable removes its inline variables so
// every page returns to the default Musicify theme.
const themePoster = computed(() => currentSong.value?.posterUrl ?? null)
const themeSeed = computed(() => currentSong.value?.id ?? 'musicify')
const themeActive = computed(() => currentSong.value !== null)
usePosterTheme(themePoster, themeSeed, themeActive)

const displayName = computed(() => auth.user?.display_name || auth.user?.email || 'Signed in')
// Public-dir asset. A bound attribute keeps Vite from trying to resolve the
// absolute URL as a module import during the production build.
const logoMark = `${import.meta.env.BASE_URL}brand/musicify-mark.png?v=2`
// The full player and share pages carry their own audio; reserve shell padding
// for the pinned bar everywhere else. Both routes hide the pinned bar so the
// page never shows two transports at once.
const hasPlayer = computed(
  () =>
    player.song !== null &&
    route.name !== 'player' &&
    route.name !== 'listen' &&
    route.name !== 'share',
)

async function signOut(): Promise<void> {
  await auth.logout()
  player.reset()
  await router.push({ name: 'login' })
}
</script>

<template>
  <div class="app-shell" :class="{ 'app-shell--with-player': hasPlayer }">
    <header class="site-header">
      <RouterLink class="brand" to="/" @click="goHome">
        <span class="brand__mark" aria-hidden="true">
          <img :src="logoMark" alt="" width="52" height="52" />
        </span>
        <span class="brand__text">
          Musicify
          <small>lyric player</small>
        </span>
      </RouterLink>

      <nav class="site-nav" aria-label="Main">
        <RouterLink class="site-nav__link" to="/" @click="goHome">Home</RouterLink>
        <RouterLink v-if="auth.isAuthenticated" class="site-nav__link" to="/library">
          Library
        </RouterLink>
        <RouterLink v-if="auth.isAuthenticated" class="site-nav__link" to="/profile">
          Profile
        </RouterLink>
      </nav>

      <div class="site-header__meta">
        <template v-if="auth.isAuthenticated">
          <span class="site-header__note">{{ displayName }}</span>
          <button class="button button--ghost button--small" type="button" @click="signOut">
            Sign out
          </button>
        </template>
        <template v-else>
          <RouterLink class="site-nav__link" to="/login">Sign in</RouterLink>
          <RouterLink class="site-nav__link" to="/register">Create account</RouterLink>
        </template>
      </div>
    </header>

    <main class="site-main">
      <RouterView />
    </main>

    <SiteFooter />

    <GlobalPlayer />
  </div>
</template>
