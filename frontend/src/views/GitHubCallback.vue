<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()
const error = ref<string | null>(null)
const working = ref(true)

onMounted(async () => {
  const params = new URLSearchParams(window.location.search)
  const code = params.get('code')
  const oauthError = params.get('error_description') || params.get('error')

  if (oauthError) {
    error.value = `GitHub sign-in was cancelled: ${oauthError}`
    working.value = false
    return
  }

  if (!code) {
    error.value = 'GitHub did not return a sign-in code. Please try again.'
    working.value = false
    return
  }

  try {
    await auth.loginWithGitHub(code)
    await router.replace('/library')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
    working.value = false
  }
})
</script>

<template>
  <section class="auth-view">
    <article class="player-card auth-card">
      <p class="track-header__eyebrow">Musicify</p>
      <h1 class="auth-card__title">
        {{ working ? 'Signing in with GitHub…' : 'GitHub sign-in failed' }}
      </h1>
      <p v-if="working" class="muted">Please wait while we set up your session.</p>
      <p v-else class="inline-warning" role="alert">{{ error }}</p>
      <p v-if="!working" class="auth-card__switch">
        <RouterLink to="/login">Back to sign in</RouterLink>
      </p>
    </article>
  </section>
</template>
