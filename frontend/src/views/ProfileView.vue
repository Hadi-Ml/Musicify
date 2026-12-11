<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import { usePlayerStore } from '@/stores/player'

const auth = useAuthStore()
const player = usePlayerStore()
const router = useRouter()

const displayName = ref(auth.user?.display_name ?? '')
const savingProfile = ref(false)
const profileError = ref<string | null>(null)
const profileMessage = ref<string | null>(null)

const password = reactive({ current: '', next: '', confirm: '' })
const savingPassword = ref(false)
const passwordError = ref<string | null>(null)
const passwordMessage = ref<string | null>(null)
const signingOut = ref(false)

const initials = computed(() => {
  const name = auth.user?.display_name || auth.user?.email || 'Musicify'
  const words = name
    .split(/\s+/)
    .map((word) => word.replace(/[^a-z0-9]/gi, ''))
    .filter(Boolean)
  if (words.length === 0) return 'M'
  return words
    .slice(0, 2)
    .map((word) => word[0]?.toUpperCase() ?? '')
    .join('')
})

const memberSince = computed(() => formatDate(auth.user?.created_at ?? null))
const lastLogin = computed(() => formatDate(auth.user?.last_login_at ?? null))
const quota = computed(() =>
  auth.user?.upload_quota_mb ? `${auth.user.upload_quota_mb} MB` : 'Unlimited',
)

function formatDate(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date)
}

function describeError(cause: unknown): string {
  return cause instanceof Error ? cause.message : String(cause)
}

async function saveProfile(): Promise<void> {
  profileError.value = null
  profileMessage.value = null
  const name = displayName.value.trim()
  if (!name) {
    profileError.value = 'A display name is required.'
    return
  }
  savingProfile.value = true
  try {
    await auth.updateProfile(name)
    displayName.value = auth.user?.display_name ?? name
    profileMessage.value = 'Profile updated.'
  } catch (cause) {
    profileError.value = describeError(cause)
  } finally {
    savingProfile.value = false
  }
}

async function savePassword(): Promise<void> {
  passwordError.value = null
  passwordMessage.value = null
  if (password.next !== password.confirm) {
    passwordError.value = 'The two new passwords do not match.'
    return
  }
  if (password.next.length < 8) {
    passwordError.value = 'Use at least 8 characters for the new password.'
    return
  }
  savingPassword.value = true
  try {
    await auth.changePassword({
      oldPassword: password.current,
      newPassword1: password.next,
      newPassword2: password.confirm,
    })
    password.current = ''
    password.next = ''
    password.confirm = ''
    passwordMessage.value = 'Password changed.'
  } catch (cause) {
    passwordError.value = describeError(cause)
  } finally {
    savingPassword.value = false
  }
}

async function signOut(): Promise<void> {
  signingOut.value = true
  try {
    await auth.logout()
    player.reset()
    await router.push('/')
  } finally {
    signingOut.value = false
  }
}
</script>

<template>
  <section class="profile-view">
    <header class="library-hero">
      <p class="track-header__eyebrow">Account</p>
      <h1>Your profile</h1>
      <p class="muted">Manage how you appear in Musicify and how you sign in.</p>
    </header>

    <div v-if="auth.user" class="profile-grid">
      <article class="player-card profile-card profile-card--identity">
        <div class="profile-identity">
          <span class="profile-avatar" aria-hidden="true">{{ initials }}</span>
          <div class="profile-identity__text">
            <h2>{{ auth.user.display_name }}</h2>
            <p class="muted">{{ auth.user.email }}</p>
            <div class="profile-badges">
              <span class="badge badge--source">{{ auth.user.role }}</span>
              <span class="badge">{{ auth.user.status.replace(/_/g, ' ') }}</span>
              <span class="badge" :class="{ 'badge--ready': auth.user.email_verified }">
                {{ auth.user.email_verified ? 'Email verified' : 'Email unverified' }}
              </span>
            </div>
          </div>
        </div>

        <dl class="profile-facts">
          <div>
            <dt>Member since</dt>
            <dd>{{ memberSince }}</dd>
          </div>
          <div>
            <dt>Last sign-in</dt>
            <dd>{{ lastLogin }}</dd>
          </div>
          <div>
            <dt>Upload quota</dt>
            <dd>{{ quota }}</dd>
          </div>
        </dl>

        <button
          class="button button--danger-ghost button--small"
          type="button"
          :disabled="signingOut"
          @click="signOut"
        >
          {{ signingOut ? 'Signing out…' : 'Sign out of Musicify' }}
        </button>
      </article>

      <article class="player-card profile-card">
        <h2>Display name</h2>
        <p class="muted">This name appears beside your uploads and in the player.</p>
        <form class="auth-form" @submit.prevent="saveProfile">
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
          <p class="muted profile-readonly">
            <span>Email</span>
            <strong>{{ auth.user.email }}</strong>
          </p>
          <p v-if="profileError" class="inline-warning" role="alert">{{ profileError }}</p>
          <p v-if="profileMessage" class="footer-note" role="status">{{ profileMessage }}</p>
          <button class="button button--primary" type="submit" :disabled="savingProfile">
            {{ savingProfile ? 'Saving…' : 'Save profile' }}
          </button>
        </form>
      </article>

      <article class="player-card profile-card">
        <h2>Change password</h2>
        <p class="muted">
          Accounts created with Google may not have a local password yet; set one from here if
          needed.
        </p>
        <form class="auth-form" @submit.prevent="savePassword">
          <label class="field">
            <span class="field__label">Current password</span>
            <input
              v-model="password.current"
              class="field__input"
              type="password"
              autocomplete="current-password"
              required
            />
          </label>
          <div class="field-row">
            <label class="field">
              <span class="field__label">New password</span>
              <input
                v-model="password.next"
                class="field__input"
                type="password"
                autocomplete="new-password"
                required
              />
            </label>
            <label class="field">
              <span class="field__label">Confirm new password</span>
              <input
                v-model="password.confirm"
                class="field__input"
                type="password"
                autocomplete="new-password"
                required
              />
            </label>
          </div>
          <p v-if="passwordError" class="inline-warning" role="alert">{{ passwordError }}</p>
          <p v-if="passwordMessage" class="footer-note" role="status">{{ passwordMessage }}</p>
          <button class="button button--ghost" type="submit" :disabled="savingPassword">
            {{ savingPassword ? 'Changing…' : 'Change password' }}
          </button>
        </form>
      </article>
    </div>

    <div v-else class="state-card">
      <h2>Profile unavailable</h2>
      <p>The account details could not be loaded. Refresh the page or sign in again.</p>
    </div>
  </section>
</template>
