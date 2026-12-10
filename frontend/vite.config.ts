import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const proxyTarget =
    env.VITE_PROXY_TARGET || process.env.VITE_PROXY_TARGET || 'http://localhost:8000'

  return {
    plugins: [vue()],

    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
      },
    },

    // Audio and artwork now stream from Django. No sample directory is served.
    publicDir: false,

    server: {
      host: '0.0.0.0',
      port: 5173,
      proxy: {
        '/api': {
          target: proxyTarget,
          changeOrigin: false,
        },
        // /share/<token> is the server-rendered link-preview shell; it redirects
        // humans to the Vue player at /listen/<token>.
        '/share': {
          target: proxyTarget,
          changeOrigin: false,
        },
      },
    },

    build: {
      target: 'es2022',
    },
  }
})
