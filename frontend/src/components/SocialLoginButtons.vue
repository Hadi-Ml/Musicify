<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { useAuthStore } from '@/stores/auth'

interface GoogleCredentialResponse {
  credential?: string
}

interface GoogleIdentityServices {
  accounts: {
    id: {
      initialize(options: {
        client_id: string
        callback: (response: GoogleCredentialResponse) => void
        auto_select?: boolean
        cancel_on_tap_outside?: boolean
        ux_mode?: 'popup' | 'redirect'
      }): void
      renderButton(
        parent: HTMLElement,
        options: {
          theme?: 'outline' | 'filled_blue' | 'filled_black'
          size?: 'large' | 'medium' | 'small'
          shape?: 'rectangular' | 'pill' | 'circle' | 'square'
          text?: 'signin_with' | 'signup_with' | 'continue_with' | 'signin'
          logo_alignment?: 'left' | 'center'
          width?: number
        },
      ): void
    }
  }
}

declare global {
  interface Window {
    google?: GoogleIdentityServices
  }
}

const props = withDefaults(
  defineProps<{
    context?: 'login' | 'register'
    disabled?: boolean
  }>(),
  { context: 'login', disabled: false },
)

const emit = defineEmits<{ success: []; error: [message: string] }>()

const auth = useAuthStore()
const googleButton = ref<HTMLDivElement | null>(null)
const googleBusy = ref(false)
const error = ref<string | null>(null)

const googleClientId = (import.meta.env.VITE_GOOGLE_CLIENT_ID ?? '').trim()
const googleConfigured = computed(() => googleClientId.length > 0)

const githubClientId = (import.meta.env.VITE_GITHUB_CLIENT_ID ?? '').trim()
const githubCallbackUrl = (import.meta.env.VITE_GITHUB_OAUTH_CALLBACK_URL ?? '').trim()

function loginWithGitHub() {
  if (!githubClientId) {
    error.value = 'GitHub login is not configured (missing VITE_GITHUB_CLIENT_ID).'
    return
  }
  // The callback is configured in the environment and must match both the
  // GitHub OAuth app and the backend's GITHUB_OAUTH_CALLBACK_URL. Falling back
  // to the current origin keeps local previews working without the variable.
  const redirectUri = githubCallbackUrl || `${window.location.origin}/auth/github/callback`
  const params = new URLSearchParams({
    client_id: githubClientId,
    redirect_uri: redirectUri,
    scope: 'user:email',
  })
  window.location.href = `https://github.com/login/oauth/authorize?${params.toString()}`
}

async function loadGoogleScript(): Promise<void> {
  if (window.google?.accounts?.id) return
  const source = 'https://accounts.google.com/gsi/client'
  const existing = document.querySelector<HTMLScriptElement>(`script[src="${source}"]`)
  if (existing) {
    await new Promise<void>((resolve, reject) => {
      existing.addEventListener('load', () => resolve(), { once: true })
      existing.addEventListener(
        'error',
        () => reject(new Error('Google sign-in failed to load.')),
        {
          once: true,
        },
      )
    })
    return
  }

  await new Promise<void>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = source
    script.async = true
    script.defer = true
    script.addEventListener('load', () => resolve(), { once: true })
    script.addEventListener('error', () => reject(new Error('Google sign-in failed to load.')), {
      once: true,
    })
    document.head.appendChild(script)
  })
}

async function handleCredential(response: GoogleCredentialResponse): Promise<void> {
  if (!response.credential) {
    error.value = 'Google did not return a sign-in token.'
    return
  }
  error.value = null
  googleBusy.value = true
  try {
    await auth.loginWithGoogle(response.credential)
    emit('success')
  } catch (cause) {
    const message = cause instanceof Error ? cause.message : String(cause)
    error.value = message
    emit('error', message)
  } finally {
    googleBusy.value = false
  }
}

onMounted(async () => {
  if (!googleConfigured.value) return
  try {
    await loadGoogleScript()
    if (!window.google?.accounts?.id || !googleButton.value) {
      throw new Error('Google sign-in is unavailable in this browser.')
    }
    window.google.accounts.id.initialize({
      client_id: googleClientId,
      callback: (response) => void handleCredential(response),
      auto_select: false,
      cancel_on_tap_outside: true,
      ux_mode: 'popup',
    })
    window.google.accounts.id.renderButton(googleButton.value, {
      theme: 'filled_black',
      size: 'large',
      shape: 'pill',
      text: props.context === 'register' ? 'signup_with' : 'continue_with',
      logo_alignment: 'left',
      width: Math.max(220, Math.min(360, googleButton.value.clientWidth || 320)),
    })
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : String(cause)
  }
})
</script>

<template>
  <div class="social-login">
    <p class="social-login__divider" aria-hidden="true"><span>or continue with</span></p>

    <div class="social-login__buttons">
      <div v-if="googleConfigured" ref="googleButton" class="social-login__google"></div>
      <button
        v-else
        class="social-button social-button--google"
        type="button"
        disabled
        title="Google login is not configured"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path
            d="M21.6 12.23c0-.71-.06-1.4-.18-2.05H12v3.88h5.38a4.6 4.6 0 0 1-2 3.02v2.51h3.24c1.9-1.75 2.98-4.32 2.98-7.36Z"
            fill="#4285f4"
          />
          <path
            d="M12 22c2.7 0 4.96-.9 6.62-2.41l-3.24-2.51c-.9.6-2.04.96-3.38.96-2.6 0-4.81-1.76-5.6-4.12H3.05v2.59A9.99 9.99 0 0 0 12 22Z"
            fill="#34a853"
          />
          <path
            d="M6.4 13.92A6 6 0 0 1 6.09 12c0-.67.11-1.32.31-1.92V7.49H3.05A9.99 9.99 0 0 0 2 12c0 1.61.38 3.14 1.05 4.51l3.35-2.59Z"
            fill="#fbbc05"
          />
          <path
            d="M12 6.04c1.47 0 2.79.51 3.83 1.5l2.87-2.87A9.6 9.6 0 0 0 12 2a9.99 9.99 0 0 0-8.95 5.49l3.35 2.59C7.19 7.8 9.4 6.04 12 6.04Z"
            fill="#ea4335"
          />
        </svg>
        <span>Continue with Google</span>
      </button>

      <button class="social-button social-button--github" type="button" @click="loginWithGitHub">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path
            d="M12 2a10 10 0 0 0-3.16 19.5c.5.09.68-.22.68-.48v-1.7c-2.78.6-3.37-1.34-3.37-1.34-.45-1.16-1.11-1.47-1.11-1.47-.91-.62.07-.61.07-.61 1 .07 1.53 1.03 1.53 1.03.9 1.53 2.34 1.09 2.91.83.09-.65.35-1.09.63-1.34-2.22-.25-4.56-1.11-4.56-4.94 0-1.09.39-1.98 1.03-2.68-.1-.25-.45-1.27.1-2.64 0 0 .84-.27 2.75 1.02a9.6 9.6 0 0 1 5 0c1.91-1.29 2.75-1.02 2.75-1.02.55 1.37.2 2.39.1 2.64.64.7 1.03 1.59 1.03 2.68 0 3.84-2.35 4.69-4.58 4.94.36.31.68.92.68 1.85v2.74c0 .27.18.58.69.48A10 10 0 0 0 12 2Z"
          />
        </svg>
        <span>Continue with GitHub</span>
      </button>
    </div>

    <p v-if="!googleConfigured" class="social-login__note">
      Add <code>VITE_GOOGLE_CLIENT_ID</code> to enable Google sign-in.
    </p>
    <p v-if="googleBusy" class="social-login__note" role="status">Signing in with Google…</p>
    <p v-if="error" class="inline-warning" role="alert">{{ error }}</p>
    <p v-if="disabled" class="social-login__note">Social sign-in is disabled.</p>
  </div>
</template>
