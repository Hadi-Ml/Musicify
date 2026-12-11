import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import { pinia } from '@/stores'
import AboutView from '@/views/AboutView.vue'
import HomeView from '@/views/HomeView.vue'
import LibraryView from '@/views/LibraryView.vue'
import LoginView from '@/views/LoginView.vue'
import PlayerView from '@/views/PlayerView.vue'
import ProfileView from '@/views/ProfileView.vue'
import RegisterView from '@/views/RegisterView.vue'
import SharedView from '@/views/SharedView.vue'
import GitHubCallback from '@/views/GitHubCallback.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/about', name: 'about', component: AboutView },
    { path: '/login', name: 'login', component: LoginView },
    { path: '/register', name: 'register', component: RegisterView },
    { path: '/profile', name: 'profile', component: ProfileView },
    { path: '/library', name: 'library', component: LibraryView },
    { path: '/auth/github/callback', name: 'github-callback', component: GitHubCallback },
    {
      path: '/player/:songId',
      name: 'player',
      component: PlayerView,
    },
    {
      path: '/listen/:token',
      name: 'listen',
      component: SharedView,
    },
    {
      // Kept as an alias for direct SPA access when no share-preview server is
      // in front; /share/<token> itself is served by Django for Open Graph.
      path: '/share/:token',
      name: 'share',
      component: SharedView,
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

// Routes a signed-out visitor may open.
const PUBLIC_ROUTES = new Set([
  'home',
  'about',
  'login',
  'register',
  'listen',
  'share',
  'github-callback',
])
// Routes that should bounce an already signed-in visitor to the library.
const GUEST_ONLY_ROUTES = new Set(['login', 'register'])

router.beforeEach(async (to) => {
  const auth = useAuthStore(pinia)
  await auth.bootstrap()

  if (!auth.isAuthenticated && !PUBLIC_ROUTES.has(String(to.name))) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (auth.isAuthenticated && GUEST_ONLY_ROUTES.has(String(to.name))) {
    return { name: 'library' }
  }
  return true
})

export default router
