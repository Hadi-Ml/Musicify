<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import SocialLoginButtons from '@/components/SocialLoginButtons.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const email = ref('')
const password = ref('')
const submitting = ref(false)
const localError = ref<string | null>(null)

async function submit(): Promise<void> {
  localError.value = null
  submitting.value = true
  try {
    await auth.login(email.value.trim(), password.value)
    const target = typeof route.query.redirect === 'string' ? route.query.redirect : '/library'
    await router.push(target)
  } catch (cause) {
    localError.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    submitting.value = false
  }
}

async function onSocialSuccess(): Promise<void> {
  const target = typeof route.query.redirect === 'string' ? route.query.redirect : '/library'
  await router.push(target)
}
</script>

<template>
  <section class="auth-view">
    <article class="player-card auth-card">
      <p class="track-header__eyebrow">Musicify</p>
      <h1 class="auth-card__title">Sign in</h1>
      <p class="muted">Your lyrics, edits and library are stored against this account.</p>

      <form class="auth-form" @submit.prevent="submit">
        <label class="field">
          <span class="field__label">Email</span>
          <input v-model="email" class="field__input" type="email" autocomplete="email" required />
        </label>
        <label class="field">
          <span class="field__label">Password</span>
          <input
            v-model="password"
            class="field__input"
            type="password"
            autocomplete="current-password"
            required
          />
        </label>

        <p v-if="localError || auth.error" class="inline-warning" role="alert">
          {{ localError || auth.error }}
        </p>

        <button class="button button--primary" type="submit" :disabled="submitting">
          {{ submitting ? 'Signing in…' : 'Sign in' }}
        </button>
      </form>

      <SocialLoginButtons @success="onSocialSuccess" />

      <p class="auth-card__switch">
        No account yet?
        <RouterLink to="/register">Create one</RouterLink>
      </p>
    </article>
  </section>
</template>
