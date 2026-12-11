import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  clearTokens,
  changePassword as apiChangePassword,
  getAccessToken,
  getCurrentUser,
  githubLogin as apiGithubLogin,
  googleLogin as apiGoogleLogin,
  login as apiLogin,
  logout as apiLogout,
  register as apiRegister,
  updateProfile as apiUpdateProfile,
  type ApiUser,
} from '@/api/client'

export type AuthStatus = 'unknown' | 'authenticating' | 'authenticated' | 'anonymous'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<ApiUser | null>(null)
  const status = ref<AuthStatus>('unknown')
  const error = ref<string | null>(null)

  const isAuthenticated = computed(() => status.value === 'authenticated')

  async function bootstrap(): Promise<void> {
    if (status.value !== 'unknown') return
    if (!getAccessToken()) {
      status.value = 'anonymous'
      return
    }
    try {
      user.value = await getCurrentUser()
      status.value = 'authenticated'
    } catch {
      clearTokens()
      user.value = null
      status.value = 'anonymous'
    }
  }

  async function login(email: string, password: string): Promise<void> {
    status.value = 'authenticating'
    error.value = null
    try {
      user.value = await apiLogin(email, password)
      status.value = 'authenticated'
    } catch (cause) {
      status.value = 'anonymous'
      error.value = cause instanceof Error ? cause.message : String(cause)
      throw cause
    }
  }

  async function loginWithGoogle(idToken: string): Promise<void> {
    status.value = 'authenticating'
    error.value = null
    try {
      user.value = await apiGoogleLogin(idToken)
      status.value = 'authenticated'
    } catch (cause) {
      status.value = 'anonymous'
      error.value = cause instanceof Error ? cause.message : String(cause)
      throw cause
    }
  }

  async function loginWithGitHub(code: string): Promise<void> {
    status.value = 'authenticating'
    error.value = null
    try {
      user.value = await apiGithubLogin(code)
      status.value = 'authenticated'
    } catch (cause) {
      status.value = 'anonymous'
      error.value = cause instanceof Error ? cause.message : String(cause)
      throw cause
    }
  }

  async function register(input: {
    email: string
    display_name: string
    password1: string
    password2: string
  }): Promise<boolean> {
    status.value = 'authenticating'
    error.value = null
    try {
      const result = await apiRegister(input)
      user.value = result.user
      status.value = result.user ? 'authenticated' : 'anonymous'
      return result.verificationRequired
    } catch (cause) {
      status.value = 'anonymous'
      error.value = cause instanceof Error ? cause.message : String(cause)
      throw cause
    }
  }

  async function logout(): Promise<void> {
    try {
      await apiLogout()
    } finally {
      user.value = null
      status.value = 'anonymous'
      error.value = null
    }
  }

  async function updateProfile(displayName: string): Promise<ApiUser> {
    const updated = await apiUpdateProfile(displayName)
    user.value = updated
    return updated
  }

  function changePassword(input: {
    oldPassword: string
    newPassword1: string
    newPassword2: string
  }): Promise<{ detail?: string }> {
    return apiChangePassword(input)
  }

  return {
    user,
    status,
    error,
    isAuthenticated,
    bootstrap,
    login,
    loginWithGoogle,
    loginWithGitHub,
    register,
    logout,
    updateProfile,
    changePassword,
  }
})
