import { useRoute } from 'vue-router'

import { useCatalogStore } from '@/stores/catalog'

/**
 * Shared handler for every "Home" link in the shell.
 *
 * Returning to the home page must also leave search/genre mode. Otherwise the
 * logo click looks broken because the same route keeps the previous filters.
 */
export function useHomeLink(): (event?: MouseEvent) => void {
  const route = useRoute()
  const catalog = useCatalogStore()

  return (event?: MouseEvent): void => {
    catalog.clearFilters()
    if (route.name === 'home') {
      event?.preventDefault()
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  }
}
