<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

import GlobalPlayer from '@/components/GlobalPlayer.vue'
import { useAuthStore } from '@/stores/auth'
import { usePlayerStore } from '@/stores/player'

const auth = useAuthStore()
const player = usePlayerStore()
const router = useRouter()
const route = useRoute()

const displayName = computed(() => auth.user?.display_name || auth.user?.email || 'Signed in')
// The full player and share pages carry their own audio; reserve shell padding
// for the pinned bar everywhere else.
const hasPlayer = computed(
  () => player.song !== null && route.name !== 'player' && route.name !== 'share',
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
      <RouterLink class="brand" to="/">
        <span class="brand__mark" aria-hidden="true">M</span>
        <span class="brand__text">
          Musicify
          <small>lyric player</small>
        </span>
      </RouterLink>

      <nav class="site-nav" aria-label="Main">
        <RouterLink class="site-nav__link" to="/">Home</RouterLink>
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

    <footer class="site-footer">
      <span>Shared catalogue · Django API · server-stored lyrics</span>
      <span>Audio is streamed from the backend; samples are seeded locally.</span>
    </footer>

    <GlobalPlayer />
  </div>
</template>
