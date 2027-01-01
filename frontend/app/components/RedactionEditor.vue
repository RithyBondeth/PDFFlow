<script setup lang="ts">
/**
 * Interactive permanent redaction editor.
 *
 * Users can click-and-drag redaction boxes directly onto any page of the PDF,
 * toggle built-in PII pattern detectors (emails, phones, cards, SSNs), and
 * enter exact words/phrases to purge across the entire document.
 */
export interface RedactionRegion {
  page: number
  x: number
  y: number
  width: number
  height: number
}

const props = defineProps<{
  pdf: File | null
  pageCount: number
  regions: RedactionRegion[]
  patterns: string[]
  terms: string[]
  fillColor: 'black' | 'white'
}>()

const emit = defineEmits<{
  update: [patch: Record<string, unknown>]
}>()

const PATTERN_PRESETS = [
  { value: 'email', label: 'Emails', hint: 'name@domain.com' },
  { value: 'phone', label: 'Phone numbers', hint: '+1 555-123-4567' },
  { value: 'credit_card', label: 'Card numbers', hint: '13–19 digit cards' },
  { value: 'ssn', label: 'SSNs', hint: '123-45-6789' },
]

// --- PDF preview ---------------------------------------------------------
const { thumbnails, sizes, unavailable, request } = usePdfThumbnails(() => props.pdf)
const totalPages = computed(() => Math.max(1, props.pageCount || 1))
const activePage = ref(1)

watch(
  [() => props.pdf, activePage],
  ([, pageNum]) => request(pageNum),
  { immediate: true },
)

const pageSize = computed(() => sizes.get(activePage.value) ?? { width: 595, height: 842 })

const pageRegions = computed(() =>
  props.regions
    .map((region, index) => ({ region, index }))
    .filter((entry) => entry.region.page === activePage.value),
)

// --- Drag to draw redaction boxes ----------------------------------------
const stageRef = ref<HTMLElement | null>(null)
const draft = ref<{ startX: number; startY: number; curX: number; curY: number } | null>(null)

function stageFraction(event: PointerEvent) {
  const stage = stageRef.value
  if (!stage) return { x: 0, y: 0 }
  const rect = stage.getBoundingClientRect()
  return {
    x: Math.min(Math.max(0, (event.clientX - rect.left) / rect.width), 1),
    y: Math.min(Math.max(0, (event.clientY - rect.top) / rect.height), 1),
  }
}

function startBox(event: PointerEvent) {
  if ((event.target as HTMLElement).closest('[data-remove-box]')) return
  const pt = stageFraction(event)
  draft.value = { startX: pt.x, startY: pt.y, curX: pt.x, curY: pt.y }
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function moveBox(event: PointerEvent) {
  if (!draft.value) return
  const pt = stageFraction(event)
  draft.value = { ...draft.value, curX: pt.x, curY: pt.y }
}

function endBox() {
  if (!draft.value) return
  const { startX, startY, curX, curY } = draft.value
  draft.value = null
  const x = Math.min(startX, curX)
  const y = Math.min(startY, curY)
  const width = Math.abs(curX - startX)
  const height = Math.abs(curY - startY)
  if (width < 0.015 || height < 0.01) return
  const next: RedactionRegion = {
    page: activePage.value,
    x: Number(x.toFixed(4)),
    y: Number(y.toFixed(4)),
    width: Number(width.toFixed(4)),
    height: Number(height.toFixed(4)),
  }
  emit('update', { regions: [...props.regions, next] })
}

const draftStyle = computed(() => {
  if (!draft.value) return null
  const { startX, startY, curX, curY } = draft.value
  return {
    left: `${Math.min(startX, curX) * 100}%`,
    top: `${Math.min(startY, curY) * 100}%`,
    width: `${Math.abs(curX - startX) * 100}%`,
    height: `${Math.abs(curY - startY) * 100}%`,
  }
})

function removeRegion(index: number) {
  emit('update', { regions: props.regions.filter((_, i) => i !== index) })
}

function clearPageRegions() {
  emit('update', { regions: props.regions.filter((r) => r.page !== activePage.value) })
}

function togglePattern(key: string) {
  const exists = props.patterns.includes(key)
  emit('update', {
    patterns: exists ? props.patterns.filter((p) => p !== key) : [...props.patterns, key],
  })
}

const termsText = ref(props.terms.join(', '))
watch(termsText, (value) => {
  const parsed = value
    .split(/[,\n]+/)
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 20)
  emit('update', { terms: parsed })
})
</script>

<template>
  <div class="grid gap-6 md:grid-cols-[1fr_290px] md:items-start">
    <!-- Left: auto-redact patterns, words, fill colour -->
    <div class="space-y-4">
      <UFormField label="Auto-redact patterns" hint="Finds and permanently removes matches across every page">
        <div class="grid gap-2 sm:grid-cols-2">
          <button
            v-for="preset in PATTERN_PRESETS"
            :key="preset.value"
            type="button"
            class="rounded-md border p-2.5 text-left transition-colors duration-200"
            :class="patterns.includes(preset.value)
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="togglePattern(preset.value)"
          >
            <span class="block text-sm font-medium text-ink">{{ preset.label }}</span>
            <span class="block text-xs text-ink-muted">{{ preset.hint }}</span>
          </button>
        </div>
      </UFormField>

      <UFormField
        label="Words or phrases to redact"
        hint="Separate multiple terms with commas (case-insensitive)"
      >
        <UInput
          v-model="termsText"
          placeholder="e.g. John Doe, Confidential Project, 123 Main St"
          class="w-full"
        />
      </UFormField>

      <UFormField label="Redaction box colour">
        <div class="flex gap-2">
          <button
            v-for="color in [
              { value: 'black' as const, label: 'Black', swatch: 'bg-black' },
              { value: 'white' as const, label: 'White', swatch: 'bg-white border border-neutral-300' },
            ]"
            :key="color.value"
            type="button"
            class="flex items-center gap-2 rounded-md border px-3 py-1.5 text-sm transition-colors"
            :class="fillColor === color.value
              ? 'border-accent-500 bg-accent-500/10 text-ink'
              : 'border-hairline text-ink-muted hover:border-hairline-strong'"
            @click="emit('update', { fillColor: color.value })"
          >
            <span class="size-3 rounded-sm" :class="color.swatch" />
            {{ color.label }}
          </button>
        </div>
      </UFormField>

      <div v-if="totalPages > 1" class="flex items-center gap-2">
        <span class="font-data text-xs uppercase tracking-[0.12em] text-ink-faint">Page</span>
        <UButton
          size="xs"
          color="neutral"
          variant="outline"
          icon="i-lucide-chevron-left"
          :disabled="activePage <= 1"
          @click="activePage = Math.max(1, activePage - 1)"
        />
        <span class="font-data text-xs tabular-nums text-ink">
          {{ activePage }} / {{ totalPages }}
        </span>
        <UButton
          size="xs"
          color="neutral"
          variant="outline"
          icon="i-lucide-chevron-right"
          :disabled="activePage >= totalPages"
          @click="activePage = Math.min(totalPages, activePage + 1)"
        />
      </div>

      <p class="flex items-start gap-2 text-xs leading-relaxed text-ink-muted">
        <UIcon name="i-lucide-shield-alert" class="mt-0.5 size-3.5 shrink-0 text-accent-ink" />
        True permanent redaction: underlying text characters and image pixels are destroyed, not just covered.
      </p>
    </div>

    <!-- Right: interactive page canvas to draw redaction boxes -->
    <figure class="space-y-2">
      <div
        ref="stageRef"
        class="relative mx-auto w-full max-w-[290px] cursor-crosshair select-none overflow-hidden rounded border border-hairline bg-white shadow-sm touch-none"
        :style="{ aspectRatio: `${pageSize.width} / ${pageSize.height}` }"
        @pointerdown.prevent="startBox"
        @pointermove="moveBox"
        @pointerup="endBox"
        @pointercancel="endBox"
      >
        <img
          v-if="thumbnails.get(activePage)"
          :src="thumbnails.get(activePage)"
          alt=""
          class="pointer-events-none absolute inset-0 size-full object-fill"
          draggable="false"
        >

        <div
          v-for="entry in pageRegions"
          :key="entry.index"
          class="group absolute border border-red-500/80"
          :class="fillColor === 'white' ? 'bg-white/95' : 'bg-black/85'"
          :style="{
            left: `${entry.region.x * 100}%`,
            top: `${entry.region.y * 100}%`,
            width: `${entry.region.width * 100}%`,
            height: `${entry.region.height * 100}%`,
          }"
        >
          <button
            type="button"
            data-remove-box
            aria-label="Remove redaction box"
            class="absolute -right-2 -top-2 flex size-4 items-center justify-center rounded-full bg-red-600 text-[10px] text-white opacity-90 shadow hover:bg-red-700"
            @click.stop="removeRegion(entry.index)"
          >
            ×
          </button>
        </div>

        <div
          v-if="draftStyle"
          class="pointer-events-none absolute border border-dashed border-red-500 bg-black/40"
          :style="draftStyle"
        />
      </div>

      <figcaption class="flex items-center justify-between text-xs text-ink-faint">
        <span>
          <template v-if="unavailable">Preview unavailable</template>
          <template v-else>Drag on page {{ activePage }} to redact ({{ regions.length }} total)</template>
        </span>
        <button
          v-if="pageRegions.length"
          type="button"
          class="text-xs text-ink-muted underline hover:text-ink"
          @click="clearPageRegions"
        >
          Clear page
        </button>
      </figcaption>
    </figure>
  </div>
</template>
