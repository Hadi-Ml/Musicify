import { createRouter, createWebHistory } from 'vue-router'

import { DEFAULT_SONG_ID } from '@/data/songs'
import PlayerView from '@/views/PlayerView.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: `/player/${DEFAULT_SONG_ID}` },
    {
      path: '/player/:songId',
      name: 'player',
      component: PlayerView,
    },
    { path: '/:pathMatch(.*)*', redirect: `/player/${DEFAULT_SONG_ID}` },
  ],
})

export default router
