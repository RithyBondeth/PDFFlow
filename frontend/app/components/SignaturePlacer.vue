<script setup lang="ts">
/**
 * Signature creator and visual page placer.
 *
 * Supports drawing on a canvas, typing a name in a script-like font, or
 * importing an existing signature image — then dragging and sizing it directly
 * on any page of the uploaded PDF. Coordinates are emitted as normalized
 * visible-page fractions (0..1) so server placement matches the preview.
 */
const props = defineProps<{
  pdf: File | null
  pageCount: number
  page: number
  x: number
  y: number
  width: number
  signatureDataUrl: string
}>()

const emit = defineEmits<{
  update: [patch: Record<string, unknown>]
}>()

type SignMode = 'draw' | 'type' | 'upload'
const mode = ref<SignMode>('draw')
const inkColor = ref<'#111827' | '#1d4ed8' | '#b91c1c'>('#111827')
const typedName = ref('')
const uploadError = ref<string | null>(null)
const sigAspect = ref(0.35)

const INK_COLORS: { value: '#111827' | '#1d4ed8' | '#b91c1c'; label: string; swatch: string }[] = [
  { value: '#111827', label: 'Black', swatch: 'bg-neutral-900' },
  { value: '#1d4ed8', label: 'Blue', swatch: 'bg-blue-700' },
  { value: '#b91c1c', label: 'Red', swatch: 'bg-red-700' },
]

// --- PDF preview ---------------------------------------------------------
const { thumbnails, sizes, unavailable, request } = usePdfThumbnails(() => props.pdf)
const totalPages = computed(() => Math.max(1, props.pageCount || 1))
const activePage = computed(() => Math.min(Math.max(1, props.page || 1), totalPages.value))

watch(
  [() => props.pdf, activePage],
  ([, pageNum]) => request(pageNum),
  { immediate: true },
)

const pageSize = computed(() => sizes.get(activePage.value) ?? { width: 595, height: 842 })

// --- Draw pad ------------------------------------------------------------
const padRef = ref<HTMLCanvasElement | null>(null)
const isDrawing = ref(false)
const hasStrokes = ref(false)

function padPoint(event: PointerEvent) {
  const canvas = padRef.value
  if (!canvas) return { x: 0, y: 0 }
  const rect = canvas.getBoundingClientRect()
  return {
    x: ((event.clientX - rect.left) / rect.width) * canvas.width,
    y: ((event.clientY - rect.top) / rect.height) * canvas.height,
  }
}

function startStroke(event: PointerEvent) {
  const canvas = padRef.value
  const ctx = canvas?.getContext('2d')
  if (!canvas || !ctx) return
  canvas.setPointerCapture(event.pointerId)
  const pt = padPoint(event)
  ctx.strokeStyle = inkColor.value
  ctx.lineWidth = 4
  ctx.lineCap = 'round'
  ctx.lineJoin = 'round'
  ctx.beginPath()
  ctx.moveTo(pt.x, pt.y)
  isDrawing.value = true
}

function moveStroke(event: PointerEvent) {
  if (!isDrawing.value) return
  const ctx = padRef.value?.getContext('2d')
  if (!ctx) return
  const pt = padPoint(event)
  ctx.lineTo(pt.x, pt.y)
  ctx.stroke()
  hasStrokes.value = true
}

function endStroke() {
  if (!isDrawing.value) return
  isDrawing.value = false
  if (hasStrokes.value) exportDrawCanvas()
}

function clearPad() {
  const canvas = padRef.value
  const ctx = canvas?.getContext('2d')
  if (canvas && ctx) ctx.clearRect(0, 0, canvas.width, canvas.height)
  hasStrokes.value = false
  emit('update', { signatureDataUrl: '' })
}

function trimAndExport(source: HTMLCanvasElement) {
  const ctx = source.getContext('2d')
  if (!ctx) return
  const { width, height } = source
  const data = ctx.getImageData(0, 0, width, height).data
  let minX = width
  let minY = height
  let maxX = -1
  let maxY = -1
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (data[(y * width + x) * 4 + 3]! > 8) {
        if (x < minX) minX = x
        if (y < minY) minY = y
        if (x > maxX) maxX = x
        if (y > maxY) maxY = y
      }
    }
  }
  if (maxX < minX || maxY < minY) {
    emit('update', { signatureDataUrl: '' })
    return
  }
  const pad = 12
  const sx = Math.max(0, minX - pad)
  const sy = Math.max(0, minY - pad)
  const sw = Math.min(width - sx, maxX - minX + 1 + pad * 2)
  const sh = Math.min(height - sy, maxY - minY + 1 + pad * 2)

  const trimmed = document.createElement('canvas')
  trimmed.width = sw
  trimmed.height = sh
  trimmed.getContext('2d')?.drawImage(source, sx, sy, sw, sh, 0, 0, sw, sh)
  sigAspect.value = sh / Math.max(1, sw)
  emit('update', { signatureDataUrl: trimmed.toDataURL('image/png') })
}

function exportDrawCanvas() {
  if (padRef.value) trimAndExport(padRef.value)
}

// --- Typed signature -----------------------------------------------------
function renderTypedSignature() {
  if (!import.meta.client) return
  const text = typedName.value.trim()
  if (!text) {
    emit('update', { signatureDataUrl: '' })
    return
  }
  const canvas = document.createElement('canvas')
  canvas.width = 900
  canvas.height = 240
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.font = 'italic 96px Georgia, "Times New Roman", serif'
  ctx.fillStyle = inkColor.value
  ctx.textBaseline = 'middle'
  ctx.fillText(text, 24, canvas.height / 2)
  trimAndExport(canvas)
}

watch([typedName, inkColor, mode], ([, , currentMode]) => {
  if (currentMode === 'type') renderTypedSignature()
})

// --- Uploaded signature image --------------------------------------------
function onImagePick(event: Event) {
  uploadError.value = null
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (!/^image\/(png|jpeg|webp)$/.test(file.type)) {
    uploadError.value = 'Choose a PNG, JPG or WEBP image.'
    return
  }
  const url = URL.createObjectURL(file)
  const img = new Image()
  img.onload = () => {
    URL.revokeObjectURL(url)
    const maxSide = 800
    const scale = Math.min(1, maxSide / Math.max(img.naturalWidth, img.naturalHeight, 1))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(img.naturalWidth * scale))
    canvas.height = Math.max(1, Math.round(img.naturalHeight * scale))
    canvas.getContext('2d')?.drawImage(img, 0, 0, canvas.width, canvas.height)
    sigAspect.value = canvas.height / Math.max(1, canvas.width)
    emit('update', { signatureDataUrl: canvas.toDataURL('image/png') })
  }
  img.onerror = () => {
    URL.revokeObjectURL(url)
    uploadError.value = 'Could not read that image.'
  }
  img.src = url
}

// --- Drag placement on page preview --------------------------------------
const stageRef = ref<HTMLElement | null>(null)
const dragging = ref(false)
const dragOffset = ref({ x: 0, y: 0 })

const boxHeightFrac = computed(() =>
  Math.min(0.5, (props.width * sigAspect.value * pageSize.value.width) / pageSize.value.height),
)

function startDrag(event: PointerEvent) {
  const stage = stageRef.value
  if (!stage) return
  const rect = stage.getBoundingClientRect()
  const pointerX = (event.clientX - rect.left) / rect.width
  const pointerY = (event.clientY - rect.top) / rect.height
  dragOffset.value = { x: pointerX - props.x, y: pointerY - props.y }
  dragging.value = true
  ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
}

function moveDrag(event: PointerEvent) {
  if (!dragging.value || !stageRef.value) return
  const rect = stageRef.value.getBoundingClientRect()
  const rawX = (event.clientX - rect.left) / rect.width - dragOffset.value.x
  const rawY = (event.clientY - rect.top) / rect.height - dragOffset.value.y
  const maxX = Math.max(0, 1 - props.width)
  const maxY = Math.max(0, 1 - boxHeightFrac.value)
  emit('update', {
    x: Number(Math.min(Math.max(0, rawX), maxX).toFixed(4)),
    y: Number(Math.min(Math.max(0, rawY), maxY).toFixed(4)),
  })
}

function endDrag() {
  dragging.value = false
}

function setPage(next: number) {
  const clamped = Math.min(Math.max(1, next), totalPages.value)
  emit('update', { page: clamped })
}
</script>

<template>
  <div class="grid gap-6 md:grid-cols-[1fr_280px] md:items-start">
    <!-- Left: signature creator + size/page controls -->
    <div class="space-y-4">
      <div class="flex flex-wrap gap-2">
        <UButton
          v-for="tab in [
            { value: 'draw' as SignMode, label: 'Draw', icon: 'i-lucide-pen-tool' },
            { value: 'type' as SignMode, label: 'Type', icon: 'i-lucide-type' },
            { value: 'upload' as SignMode, label: 'Upload image', icon: 'i-lucide-image' },
          ]"
          :key="tab.value"
          :color="mode === tab.value ? 'primary' : 'neutral'"
          :variant="mode === tab.value ? 'solid' : 'outline'"
          :icon="tab.icon"
          size="sm"
          @click="mode = tab.value"
        >
          {{ tab.label }}
        </UButton>
      </div>

      <!-- Ink colour (for Draw & Type) -->
      <div v-if="mode !== 'upload'" class="flex items-center gap-2">
        <span class="font-data text-[11px] uppercase tracking-[0.14em] text-ink-faint">Ink</span>
        <button
          v-for="color in INK_COLORS"
          :key="color.value"
          type="button"
          class="flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs transition-colors"
          :class="inkColor === color.value
            ? 'border-accent-500 bg-accent-500/10 text-ink'
            : 'border-hairline text-ink-muted hover:border-hairline-strong'"
          @click="inkColor = color.value"
        >
          <span class="size-2.5 rounded-full" :class="color.swatch" />
          {{ color.label }}
        </button>
      </div>

      <!-- Draw canvas -->
      <div v-if="mode === 'draw'" class="space-y-2">
        <div class="relative overflow-hidden rounded-md border border-hairline bg-white">
          <canvas
            ref="padRef"
            width="640"
            height="200"
            class="block h-36 w-full cursor-crosshair touch-none"
            @pointerdown="startStroke"
            @pointermove="moveStroke"
            @pointerup="endStroke"
            @pointercancel="endStroke"
          />
          <span
            v-if="!hasStrokes"
            class="pointer-events-none absolute inset-0 flex items-center justify-center text-xs text-neutral-400"
          >
            Sign here with mouse or touch
          </span>
        </div>
        <div class="flex justify-end">
          <UButton
            size="xs"
            color="neutral"
            variant="ghost"
            icon="i-lucide-eraser"
            :disabled="!hasStrokes"
            @click="clearPad"
          >
            Clear pad
          </UButton>
        </div>
      </div>

      <!-- Type signature -->
      <UFormField v-else-if="mode === 'type'" label="Your signature">
        <UInput
          v-model="typedName"
          placeholder="Type your name…"
          maxlength="60"
          class="w-full"
        />
      </UFormField>

      <!-- Upload signature image -->
      <UFormField
        v-else
        label="Signature image"
        hint="PNG with transparent background works best"
        :error="uploadError ?? undefined"
      >
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp"
          class="block w-full text-sm text-ink-muted file:mr-3 file:rounded-md file:border file:border-hairline file:bg-transparent file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-ink hover:file:border-hairline-strong"
          @change="onImagePick"
        >
      </UFormField>

      <!-- Width slider -->
      <UFormField :label="`Signature size (${Math.round(width * 100)}% of page width)`">
        <input
          type="range"
          min="0.10"
          max="0.65"
          step="0.01"
          :value="width"
          class="w-full accent-accent-500"
          @input="emit('update', { width: Number(($event.target as HTMLInputElement).value) })"
        >
      </UFormField>

      <!-- Page selector -->
      <div v-if="totalPages > 1" class="flex items-center gap-2">
        <span class="font-data text-xs uppercase tracking-[0.12em] text-ink-faint">Page</span>
        <UButton
          size="xs"
          color="neutral"
          variant="outline"
          icon="i-lucide-chevron-left"
          :disabled="activePage <= 1"
          @click="setPage(activePage - 1)"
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
          @click="setPage(activePage + 1)"
        />
      </div>
    </div>

    <!-- Right: interactive page placement stage -->
    <figure class="space-y-2">
      <div
        ref="stageRef"
        class="relative mx-auto w-full max-w-[280px] select-none overflow-hidden rounded border border-hairline bg-white shadow-sm"
        :style="{ aspectRatio: `${pageSize.width} / ${pageSize.height}` }"
      >
        <img
          v-if="thumbnails.get(activePage)"
          :src="thumbnails.get(activePage)"
          alt=""
          class="pointer-events-none absolute inset-0 size-full object-fill"
          draggable="false"
        >

        <div
          v-if="signatureDataUrl"
          class="absolute cursor-grab rounded border border-dashed border-accent-500 bg-accent-500/5 active:cursor-grabbing"
          :style="{
            left: `${x * 100}%`,
            top: `${y * 100}%`,
            width: `${width * 100}%`,
          }"
          @pointerdown.prevent="startDrag"
          @pointermove="moveDrag"
          @pointerup="endDrag"
          @pointercancel="endDrag"
        >
          <img
            :src="signatureDataUrl"
            alt="Signature placement"
            class="pointer-events-none block w-full"
            draggable="false"
          >
        </div>
      </div>
      <figcaption class="text-center text-xs text-ink-faint">
        <template v-if="unavailable">Preview unavailable for this PDF</template>
        <template v-else-if="signatureDataUrl">Drag the signature on page {{ activePage }}</template>
        <template v-else>Create a signature to place it on page {{ activePage }}</template>
      </figcaption>
    </figure>
  </div>
</template>
