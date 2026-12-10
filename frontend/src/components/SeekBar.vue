<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    currentTimeMs: number
    durationMs: number
    disabled?: boolean
  }>(),
  {
    disabled: false,
  },
)

const emit = defineEmits<{
  seek: [ms: number]
}>()

const maxSeconds = computed(() => Math.max(1, props.durationMs) / 1000)
const valueSeconds = computed(() =>
  Math.min(Math.max(props.currentTimeMs, 0) / 1000, maxSeconds.value),
)
const progress = computed(() => {
  if (props.durationMs <= 0) return 0
  return Math.min(100, Math.max(0, (props.currentTimeMs / props.durationMs) * 100))
})

function onInput(event: Event): void {
  emit('seek', Number((event.target as HTMLInputElement).value) * 1000)
}
</script>

<template>
  <input
    class="seek-bar"
    type="range"
    min="0"
    :max="maxSeconds"
    step="0.05"
    :value="valueSeconds"
    :style="{ '--seek-progress': `${progress}%` }"
    :disabled="disabled"
    aria-label="Seek"
    @input="onInput"
  />
</template>
