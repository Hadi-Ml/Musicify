<template>
  <div class="flex items-center justify-center h-screen bg-gray-900 text-white">
    <div class="text-center">
      <h2 class="text-2xl font-bold mb-4">Signing in with GitHub...</h2>
      <p class="text-gray-400">Please wait while we set up your session.</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

onMounted(async () => {
  // لاگ برای اینکه ببینیم کامپوننت لود میشه یا نه
  console.log('GitHubCallback mounted!')
  
  const urlParams = new URLSearchParams(window.location.search)
  const code = urlParams.get('code')
  
  console.log('Code from URL:', code)

  if (!code) {
    console.error('No code found in URL, redirecting to login')
    router.push('/login')
    return
  }

  try {
    // استفاده از استور (همونطور که گفتم)
    await auth.loginWithGitHub(code)
    router.push('/library')
  } catch (error) {
    console.error('Login failed:', error)
    router.push('/login')
  }
})
</script>