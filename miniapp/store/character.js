import { defineStore } from 'pinia'
import { listCharacters } from '../api'

export const useCharacterStore = defineStore('character', {
  state: () => ({ list: [], loaded: false, loading: false }),
  actions: {
    async fetch(force = false) {
      if (this.loading || (this.loaded && !force)) return this.list
      this.loading = true
      try {
        const data = await listCharacters()
        // 防御：后端可能返回数组或 { items: [...] }
        this.list = Array.isArray(data) ? data : data.items || []
        this.loaded = true
      } finally {
        this.loading = false
      }
      return this.list
    },
    byId(id) {
      return this.list.find((c) => String(c.id) === String(id)) || null
    }
  }
})
