<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'

import SocialLoginButtons from '@/components/SocialLoginButtons.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

const email = ref('')
const displayName = ref('')
const password = ref('')
const passwordConfirm = ref('')
const submitting = ref(false)
const localError = ref<string | null>(null)
const localMessage = ref<string | null>(null)

async function submit(): Promise<void> {
  localError.value = null
  localMessage.value = null
  if (password.value !== passwordConfirm.value) {
    localError.value = 'The two passwords do not match.'
    return
  }
  submitting.value = true
  try {
    const verificationRequired = await auth.register({
      email: email.value.trim(),
      display_name: displayName.value.trim(),
      password1: password.value,
      password2: passwordConfirm.value,
    })
    if (verificationRequired) {
      localMessage.value =
        'Account created. Check your inbox for the verification link before signing in.'
      return
    }
    await router.push('/library')
  } catch (cause) {
    localError.value = cause instanceof Error ? cause.message : String(cause)
  } finally {
    submitting.value = false
  }
}

async function onSocialSuccess(): Promise<void> {
  await router.push('/library')
}
</script>

<template>
  <section class="auth-view">
    <article class="player-card auth-card">
      <p class="track-header__eyebrow">Musicify</p>
      <h1 class="auth-card__title">Create account</h1>

      <form class="auth-form" @submit.prevent="submit">
        <label class="field">
          <span class="field__label">Display name</span>
          <input
            v-model="displayName"
            class="field__input"
            type="text"
            autocomplete="nickname"
            required
          />
        </label>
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
            autocomplete="new-password"
            required
          />
        </label>
        <label class="field">
          <span class="field__label">Confirm password</span>
          <input
            v-model="passwordConfirm"
            class="field__input"
            type="password"
            autocomplete="new-password"
            required
          />
        </label>

        <p v-if="localError || auth.error" class="inline-warning" role="alert">
          {{ localError || auth.error }}
        </p>
        <p v-if="localMessage" class="footer-note" role="status">{{ localMessage }}</p>

        <button class="button button--primary" type="submit" :disabled="submitting">
          {{ submitting ? 'Creating account…' : 'Create account' }}
        </button>
      </form>

      <SocialLoginButtons context="register" @success="onSocialSuccess" />

      <p class="auth-card__switch">
        Already registered?
        <RouterLink to="/login">Sign in</RouterLink>
      </p>
    </article>
  </section>
</template>
