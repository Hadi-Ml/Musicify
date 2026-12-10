<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { EditorLine } from '@/utils/lyricsPatch'
import { formatTimestamp, parseTimestamp } from '@/utils/time'

const props = defineProps<{
  open: boolean
  disabled: boolean
  lines: EditorLine[]
  currentIndex: number
  currentTimeMs: number
  dirty: boolean
  formatLabel: string
  canRestoreOriginal?: boolean
}>()

const emit = defineEmits<{
  close: []
  discard: []
  restoreOriginal: []
  stamp: [index: number]
  nudge: [index: number, deltaMs: number]
  seek: [index: number]
  setTime: [index: number, ms: number]
  updateText: [index: number, text: string]
  addLine: [afterIndex: number]
  removeLine: [index: number]
}>()

const selectedIndex = ref(0)
const invalidIndex = ref(-1)
const listEl = ref<HTMLElement | null>(null)
// Text/timestamp inputs keep a local draft while they have focus. The player
// updates `currentTimeMs` several times a second; without the drafts Vue would
// re-apply the old `Value` binding over whatever the user has typed but not
// committed yet.
const draftText = ref<Record<number, string>>({})
const draftTime = ref<Record<number, string>>({})

function clampSelection(): void {
  if (props.lines.length === 0) {
    selectedIndex.value = 0
    return
  }
  if (selectedIndex.value < 0 || selectedIndex.value >= props.lines.length) {
    selectedIndex.value = props.lines.length - 1
  }
}

function select(index: number): void {
  selectedIndex.value = index
  const row = listEl.value?.querySelector<HTMLElement>(`[data-row="${index}"]`)
  row?.scrollIntoView({ block: 'nearest' })
}

function stampAt(index: number): void {
  if (props.disabled || index < 0 || index >= props.lines.length) return
  emit('stamp', index)
  if (index + 1 < props.lines.length) select(index + 1)
}

function commitInput(line: EditorLine, event: Event): void {
  const input = event.target as HTMLInputElement
  const parsed = parseTimestamp(input.value)
  if (parsed === null) {
    invalidIndex.value = line.index
    delete draftTime.value[line.index]
    input.value = formatTimestamp(line.startMs)
    return
  }
  invalidIndex.value = -1
  emit('setTime', line.index, parsed)
  delete draftTime.value[line.index]
}

function draftTimestamp(line: EditorLine, event: Event): void {
  draftTime.value[line.index] = (event.target as HTMLInputElement).value
}

function commitText(line: EditorLine, event: Event): void {
  const input = event.target as HTMLInputElement
  const next = input.value
  if (next !== line.text) emit('updateText', line.index, next)
  delete draftText.value[line.index]
}

function draftLyric(line: EditorLine, event: Event): void {
  draftText.value[line.index] = (event.target as HTMLInputElement).value
}

function addAfter(index: number): void {
  if (props.disabled) return
  emit('addLine', index)
  select(Math.min(index + 1, props.lines.length))
}

function addAtEnd(): void {
  if (props.disabled || props.lines.length === 0) return
  emit('addLine', props.lines.length - 1)
  select(props.lines.length)
}

function removeAt(index: number): void {
  if (props.disabled || props.lines.length <= 1) return
  emit('removeLine', index)
  select(Math.max(0, index - 1))
}

function handleKeydown(event: KeyboardEvent): void {
  if (!props.open || props.disabled) return
  if (event.code !== 'Space' || event.repeat) return

  const target = event.target as HTMLElement | null
  if (target?.closest('input, textarea, select, button, audio, [contenteditable="true"]')) return

  event.preventDefault()
  stampAt(selectedIndex.value)
}

watch(
  () => props.lines,
  (lines) => {
    clampSelection()
    const valid = new Set(lines.map((line) => line.index))
    for (const key of Object.keys(draftText.value)) {
      if (!valid.has(Number(key))) delete draftText.value[Number(key)]
    }
    for (const key of Object.keys(draftTime.value)) {
      if (!valid.has(Number(key))) delete draftTime.value[Number(key)]
    }
  },
  { deep: false },
)

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
  if (props.currentIndex >= 0 && props.currentIndex < props.lines.length) {
    selectedIndex.value = props.currentIndex
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <section class="editor" aria-label="Lyric timing editor">
    <header class="editor__header">
      <div>
        <h2 class="editor__title">Lyric editor</h2>
        <p class="editor__subtitle">
          {{ formatLabel }} · {{ lines.length }} lines ·
          <span :class="['editor__dirty', { 'editor__dirty--on': dirty }]">
            {{ dirty ? 'unsaved edits' : 'saved lyrics' }}
          </span>
        </p>
      </div>
      <div class="editor__header-actions">
        <button
          v-if="canRestoreOriginal"
          class="button button--ghost"
          type="button"
          title="Delete your saved lyric edits and load the original catalogue lyrics"
          @click="emit('restoreOriginal')"
        >
          Restore original lyrics
        </button>
        <button
          class="button button--danger-ghost"
          type="button"
          title="Discard unsaved lyric edits"
          :disabled="!dirty"
          @click="emit('discard')"
        >
          Discard
        </button>
        <button class="button button--ghost" type="button" @click="emit('close')">Close</button>
      </div>
    </header>

    <div class="editor__hint">
      <span class="editor__kbd">Space</span>
      stamps the selected line at the playhead and advances. Edit the lyric text inline, or insert
      and delete lines. Click a row to select it.
    </div>

    <div ref="listEl" class="editor__list">
      <div
        v-for="line in lines"
        :key="line.index"
        :data-row="line.index"
        :class="[
          'editor-row',
          {
            'editor-row--selected': selectedIndex === line.index,
            'editor-row--current': currentIndex === line.index,
            'editor-row--edited': line.startMs !== line.originalStartMs,
          },
        ]"
        @click="select(line.index)"
      >
        <span class="editor-row__index">{{ String(line.index + 1).padStart(2, '0') }}</span>

        <input
          class="editor-row__time"
          :class="{ 'editor-row__time--invalid': invalidIndex === line.index }"
          type="text"
          inputmode="decimal"
          :value="draftTime[line.index] ?? formatTimestamp(line.startMs)"
          :aria-label="`Timestamp for line ${line.index + 1}`"
          @click.stop
          @input="draftTimestamp(line, $event)"
          @change="commitInput(line, $event)"
          @keydown.enter="($event.target as HTMLInputElement).blur()"
        />

        <div class="editor-row__lyric" @click.stop>
          <input
            class="editor-row__text"
            type="text"
            :value="draftText[line.index] ?? line.text"
            placeholder="Empty line"
            :aria-label="`Lyric text for line ${line.index + 1}`"
            @input="draftLyric(line, $event)"
            @change="commitText(line, $event)"
            @keydown.enter="($event.target as HTMLInputElement).blur()"
          />
          <span v-if="line.wordCount > 0" class="editor-row__words">
            {{ line.wordCount }} words
          </span>
        </div>

        <div class="editor-row__actions" @click.stop>
          <button
            class="icon-button"
            type="button"
            title="Seek here"
            @click="emit('seek', line.index)"
          >
            ↦
          </button>
          <button
            class="icon-button icon-button--add"
            type="button"
            title="Insert a line after this row"
            :disabled="disabled"
            @click="addAfter(line.index)"
          >
            ＋
          </button>
          <button
            class="icon-button"
            type="button"
            title="Nudge -100 ms"
            @click="emit('nudge', line.index, -100)"
          >
            −100
          </button>
          <button
            class="icon-button"
            type="button"
            title="Nudge -10 ms"
            @click="emit('nudge', line.index, -10)"
          >
            −10
          </button>
          <button
            class="icon-button"
            type="button"
            title="Nudge +10 ms"
            @click="emit('nudge', line.index, 10)"
          >
            +10
          </button>
          <button
            class="icon-button"
            type="button"
            title="Nudge +100 ms"
            @click="emit('nudge', line.index, 100)"
          >
            +100
          </button>
          <button class="button button--stamp" type="button" @click="stampAt(line.index)">
            Stamp
          </button>
          <button
            class="icon-button icon-button--danger"
            type="button"
            title="Delete this line"
            :disabled="disabled || lines.length <= 1"
            @click="removeAt(line.index)"
          >
            ×
          </button>
        </div>
      </div>
    </div>

    <footer class="editor__footer">
      <span class="editor__clock">Playhead {{ formatTimestamp(currentTimeMs) }}</span>
      <div class="editor__footer-actions">
        <button
          class="button button--ghost"
          type="button"
          :disabled="disabled || lines.length === 0"
          @click="addAtEnd"
        >
          + Add line
        </button>
      </div>
    </footer>
  </section>
</template>
