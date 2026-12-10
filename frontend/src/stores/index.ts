import { createPinia } from 'pinia'

/** Shared Pinia instance so router guards can use stores before mount. */
export const pinia = createPinia()
