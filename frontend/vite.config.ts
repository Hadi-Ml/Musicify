import { fileURLToPath, URL } from 'node:url'

import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const repoRoot = fileURLToPath(new URL('..', import.meta.url))
const samplesDir = fileURLToPath(new URL('../samples', import.meta.url))

export default defineConfig(({ command }) => ({
  plugins: [vue()],

  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },

  // Serve the local sample library in dev only. In a production build the
  // copyrighted samples must never be copied into dist/.
  publicDir: command === 'serve' ? samplesDir : false,

  server: {
    host: '0.0.0.0',
    port: 5173,
    fs: {
      // `?raw` imports and the dev publicDir live one level above the app.
      allow: [repoRoot],
    },
  },

  build: {
    target: 'es2022',
  },
}))
