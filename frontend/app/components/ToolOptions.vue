<script setup lang="ts">
import type { PipelineStep } from '~/components/PipelineBuilder.vue'
import type { RedactionRegion } from '~/components/RedactionEditor.vue'
import type { FileFamily, Operation } from '~/types/api'
import type { OrganizedPage } from '~/utils/pageOrganizer'
import type {
  WatermarkAngle,
  WatermarkColor,
  WatermarkLayout,
  WatermarkSize,
} from '~/utils/watermarkLayout'
import { createPagePlan } from '~/utils/pageOrganizer'

/**
 * Per-tool option form. Kept explicit rather than generated from the JSON
 * schema: each tool has a handful of options and a hand-written control reads
 * far better than a generic schema renderer.
 */
const props = defineProps<{
  operation: Operation
  pageCount?: number | null
  /** The browser's copy of the upload, for local page previews. */
  file?: File | null
  /** Every upload's local copy with its family, for tools that mix inputs. */
  localFiles?: { family: FileFamily; file: File | null }[]
}>()
const options = defineModel<Record<string, unknown>>({ required: true })
/** Whether the current options can be submitted. */
const valid = defineModel<boolean>('valid', { default: true })

function set(key: string, value: unknown) {
  options.value = { ...options.value, [key]: value }
}

// Watermark takes one PDF and optionally one image, in either order.
const watermarkPdf = computed(
  () => props.localFiles?.find((entry) => entry.family === 'pdf')?.file ?? null,
)
const watermarkImage = computed(
  () => props.localFiles?.find((entry) => entry.family === 'image')?.file ?? null,
)

// Sensible defaults so the run button works without touching anything.
watch(
  () => [props.operation.key, props.pageCount, watermarkImage.value !== null] as const,
  ([key, pageCount, hasImage]) => {
    if (key === 'compress') options.value = { level: 'medium' }
    else if (key === 'rotate') options.value = { angle: 90, pages: '' }
    else if (key === 'split') options.value = { mode: 'every_page', ranges: '' }
    else if (key === 'organize') options.value = { pages: createPagePlan(pageCount ?? 0) }
    else if (key === 'images_to_pdf') options.value = { pageSize: 'fit', margin: 'none' }
    else if (key === 'pdf_to_images') options.value = { format: 'png', dpi: 150, pages: '' }
    else if (key === 'protect') options.value = { password: '', allowPrinting: true, allowCopying: true }
    else if (key === 'unlock') options.value = { password: '' }
    else if (key === 'extract_images') options.value = { format: 'original', skipSmall: true, pages: '' }
    else if (key === 'page_numbers') {
      options.value = {
        position: 'bottom_center',
        format: 'number',
        fontSize: 11,
        startAt: 1,
        pages: '',
      }
    }
    else if (key === 'sign') {
      options.value = {
        page: 1,
        x: 0.62,
        y: 0.80,
        width: 0.26,
        signatureDataUrl: '',
      }
    }
    else if (key === 'ocr') {
      options.value = {
        language: 'eng',
        mode: 'skip_text',
        deskew: true,
      }
    }
    else if (key === 'redact') {
      options.value = {
        regions: [],
        patterns: [],
        terms: [],
        fillColor: 'black',
      }
    }
    else if (key === 'pipeline') {
      options.value = {
        steps: [
          { operation: 'strip_metadata', options: {} },
          { operation: 'compress', options: { level: 'medium' } },
        ],
      }
    }
    else if (key === 'pdf_to_word') {
      options.value = { includeImages: true, pages: '' }
    }
    else if (key === 'pdf_to_text') {
      options.value = { format: 'markdown', includePageBreaks: true, pages: '' }
    }
    else if (key === 'compare') {
      options.value = { mode: 'both' }
    }
    else if (key === 'watermark') {
      options.value = {
        // An image uploaded with the PDF can only mean an image watermark.
        mode: hasImage ? 'image' : 'text',
        ...(hasImage ? {} : { text: 'CONFIDENTIAL', color: 'gray' }),
        size: 'medium',
        opacity: 0.3,
        angle: 45,
        layout: 'center',
        pages: '',
      }
    }
    else options.value = {}
  },
  { immediate: true },
)

const watermarkText = computed(() => (options.value.text as string | undefined) ?? '')
// Latin-1 is what the server's standard font can draw; anything else would
// come back as stand-in glyphs, so it is caught here before the round trip.
const watermarkTextProblem = computed(() => {
  if (options.value.mode !== 'text') return null
  if (!watermarkText.value.trim()) return 'Enter the watermark text'
  if (watermarkText.value.length > 100) return 'Keep it to 100 characters or fewer'
  if (/[^\x00-\xff]/.test(watermarkText.value)) {
    return 'Use Latin letters, numbers and punctuation. Other scripts are not supported yet.'
  }
  return null
})

const WATERMARK_COLORS_LIST = [
  { value: 'gray', label: 'Gray', swatch: 'bg-neutral-500' },
  { value: 'red', label: 'Red', swatch: 'bg-red-600' },
  { value: 'blue', label: 'Blue', swatch: 'bg-blue-600' },
  { value: 'black', label: 'Black', swatch: 'bg-black' },
]
const WATERMARK_SIZES = [
  { value: 'small', label: 'Small' },
  { value: 'medium', label: 'Medium' },
  { value: 'large', label: 'Large' },
]

const PAGE_NUMBER_POSITIONS = [
  { value: 'top_left', label: 'Top left' },
  { value: 'top_center', label: 'Top center' },
  { value: 'top_right', label: 'Top right' },
  { value: 'bottom_left', label: 'Bottom left' },
  { value: 'bottom_center', label: 'Bottom center' },
  { value: 'bottom_right', label: 'Bottom right' },
]

const PAGE_NUMBER_FORMATS = [
  { value: 'number', label: '1, 2, 3', hint: 'Page number only' },
  { value: 'page_of_total', label: '1 / 12', hint: 'Number and total' },
  { value: 'page_word_of_total', label: 'Page 1 of 12', hint: 'Full label' },
]

const PAGE_NUMBER_SIZES = [
  { value: 9, label: 'Small (9 pt)' },
  { value: 11, label: 'Medium (11 pt)' },
  { value: 14, label: 'Large (14 pt)' },
]

const OCR_LANGUAGES = [
  { value: 'eng', label: 'English' },
  { value: 'khm', label: 'Khmer' },
  { value: 'eng+khm', label: 'English + Khmer' },
  { value: 'fra', label: 'French' },
  { value: 'deu', label: 'German' },
  { value: 'spa', label: 'Spanish' },
]

const OCR_MODES = [
  { value: 'skip_text', label: 'Scanned pages only', hint: 'Skips pages that already have selectable text' },
  { value: 'redo', label: 'Refresh text layer', hint: 'Re-runs OCR while keeping original images' },
  { value: 'force', label: 'Force every page', hint: 'Rasterizes and re-OCRs all pages' },
]

function patchOptions(patch: Record<string, unknown>) {
  options.value = { ...options.value, ...patch }
}

const startAtProblem = computed(() => {
  if (props.operation.key !== 'page_numbers') return null
  const value = options.value.startAt
  if (typeof value !== 'number' || !Number.isInteger(value) || value < 1 || value > 99999) {
    return 'Enter a whole number between 1 and 99,999'
  }
  return null
})

function setStartAt(raw: string | number) {
  const parsed = Number(raw)
  set('startAt', Number.isFinite(parsed) ? Math.trunc(parsed) : raw)
}

// The confirmation lives only here. It is never part of `options`, so it is
// never sent anywhere.
const confirmPassword = ref('')
const showPassword = ref(false)
const password = computed(() => (options.value.password as string | undefined) ?? '')

// Cleared together with the password (after a run, or on switching tool).
watch(password, (value) => {
  if (!value) confirmPassword.value = ''
})

const passwordMismatch = computed(
  () =>
    props.operation.key === 'protect' &&
    confirmPassword.value.length > 0 &&
    confirmPassword.value !== password.value,
)

watchEffect(() => {
  const key = props.operation.key
  if (key === 'protect') valid.value = password.value.length > 0 && confirmPassword.value === password.value
  else if (key === 'unlock') valid.value = password.value.length > 0
  else if (key === 'watermark') valid.value = watermarkTextProblem.value === null
  else if (key === 'page_numbers') valid.value = startAtProblem.value === null
  else if (key === 'sign') {
    const sig = options.value.signatureDataUrl
    valid.value = typeof sig === 'string' && sig.startsWith('data:image/png;base64,')
  }
  else if (key === 'redact') {
    const regions = (options.value.regions as RedactionRegion[] | undefined) ?? []
    const patterns = (options.value.patterns as string[] | undefined) ?? []
    const terms = (options.value.terms as string[] | undefined) ?? []
    valid.value = regions.length > 0 || patterns.length > 0 || terms.length > 0
  }
  else if (key === 'pipeline') {
    const steps = (options.value.steps as PipelineStep[] | undefined) ?? []
    valid.value = steps.length > 0 && steps.every((step) => {
      if (step.operation === 'protect') {
        return typeof step.options.password === 'string' && step.options.password.length > 0
      }
      if (step.operation === 'watermark') {
        return typeof step.options.text === 'string' && step.options.text.trim().length > 0
      }
      return true
    })
  }
  else valid.value = true
})

const PAGE_SIZES = [
  { value: 'fit', label: 'Fit image', hint: 'Each page matches its image' },
  { value: 'a4', label: 'A4', hint: '210 × 297 mm' },
  { value: 'letter', label: 'Letter', hint: '8.5 × 11 in' },
]

const MARGINS = [
  { value: 'none', label: 'None' },
  { value: 'small', label: 'Small' },
  { value: 'large', label: 'Large' },
]

const IMAGE_FORMATS = [
  { value: 'png', label: 'PNG', hint: 'Sharp text, larger files' },
  { value: 'jpeg', label: 'JPEG', hint: 'Small files, best for photos' },
  { value: 'webp', label: 'WEBP', hint: 'Smallest, for the web' },
]

const RESOLUTIONS = [
  { value: 72, label: '72 DPI', hint: 'Screen preview' },
  { value: 150, label: '150 DPI', hint: 'Recommended' },
  { value: 300, label: '300 DPI', hint: 'Print quality' },
]

const COMPRESSION_LEVELS = [
  { value: 'low', label: 'Low', hint: 'Best quality, keeps text crisp' },
  { value: 'medium', label: 'Medium', hint: 'Recommended balance, text stays selectable' },
  { value: 'high', label: 'High', hint: 'Smallest images, text stays selectable' },
]
</script>

<template>
  <div class="panel space-y-5 p-5 sm:p-6">
    <h2 class="font-data text-xs uppercase tracking-[0.2em] text-ink-faint">
      Options
    </h2>

    <!-- Compress -->
    <div v-if="operation.key === 'compress'" class="grid gap-2 sm:grid-cols-3">
      <button
        v-for="level in COMPRESSION_LEVELS"
        :key="level.value"
        type="button"
        class="rounded-md border p-3 text-left transition-colors duration-200"
        :class="options.level === level.value
          ? 'border-accent-500 bg-accent-500/10'
          : 'border-hairline hover:border-hairline-strong'"
        @click="set('level', level.value)"
      >
        <span class="block font-medium text-ink">{{ level.label }}</span>
        <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ level.hint }}</span>
      </button>
    </div>

    <!-- Rotate -->
    <template v-else-if="operation.key === 'rotate'">
      <UFormField label="Angle">
        <div class="flex gap-2">
          <UButton
            v-for="angle in [90, 180, 270]"
            :key="angle"
            :color="options.angle === angle ? 'primary' : 'neutral'"
            :variant="options.angle === angle ? 'solid' : 'outline'"
            @click="set('angle', angle)"
          >
            {{ angle }}°
          </UButton>
        </div>
      </UFormField>
      <UFormField label="Pages" hint="Leave blank to rotate every page">
        <UInput
          :model-value="(options.pages as string) ?? ''"
          placeholder="e.g. 1-3,7"
          @update:model-value="set('pages', $event)"
        />
      </UFormField>
    </template>

    <!-- Split -->
    <template v-else-if="operation.key === 'split'">
      <UFormField label="How to split">
        <URadioGroup
          :model-value="options.mode as string"
          :items="[
            { value: 'every_page', label: 'One PDF per page' },
            { value: 'ranges', label: 'By page range' },
          ]"
          @update:model-value="set('mode', $event)"
        />
      </UFormField>
      <UFormField
        v-if="options.mode === 'ranges'"
        label="Ranges"
        hint="Each range becomes its own PDF"
      >
        <UInput
          :model-value="(options.ranges as string) ?? ''"
          placeholder="e.g. 1-3,4-6,7"
          @update:model-value="set('ranges', $event)"
        />
      </UFormField>
    </template>

    <!-- Extract pages -->
    <UFormField
      v-else-if="operation.key === 'extract_pages'"
      label="Pages to keep"
      hint="Blank keeps every page"
    >
      <UInput
        :model-value="(options.pages as string) ?? ''"
        placeholder="e.g. 2,5-9"
        @update:model-value="set('pages', $event)"
      />
    </UFormField>

    <!-- Images to PDF -->
    <template v-else-if="operation.key === 'images_to_pdf'">
      <UFormField label="Page size">
        <div class="grid gap-2 sm:grid-cols-3">
          <button
            v-for="size in PAGE_SIZES"
            :key="size.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.pageSize === size.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('pageSize', size.value)"
          >
            <span class="block font-medium text-ink">{{ size.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ size.hint }}</span>
          </button>
        </div>
      </UFormField>
      <UFormField label="Margin">
        <div class="flex gap-2">
          <UButton
            v-for="margin in MARGINS"
            :key="margin.value"
            :color="options.margin === margin.value ? 'primary' : 'neutral'"
            :variant="options.margin === margin.value ? 'solid' : 'outline'"
            @click="set('margin', margin.value)"
          >
            {{ margin.label }}
          </UButton>
        </div>
      </UFormField>
    </template>

    <!-- PDF to images -->
    <template v-else-if="operation.key === 'pdf_to_images'">
      <UFormField label="Image format">
        <div class="grid gap-2 sm:grid-cols-3">
          <button
            v-for="format in IMAGE_FORMATS"
            :key="format.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.format === format.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('format', format.value)"
          >
            <span class="block font-medium text-ink">{{ format.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ format.hint }}</span>
          </button>
        </div>
      </UFormField>
      <UFormField label="Resolution">
        <div class="grid gap-2 sm:grid-cols-3">
          <button
            v-for="resolution in RESOLUTIONS"
            :key="resolution.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.dpi === resolution.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('dpi', resolution.value)"
          >
            <span class="block font-medium text-ink">{{ resolution.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ resolution.hint }}</span>
          </button>
        </div>
      </UFormField>
      <UFormField label="Pages" hint="Leave blank to convert every page">
        <UInput
          :model-value="(options.pages as string) ?? ''"
          placeholder="e.g. 1-3,7"
          @update:model-value="set('pages', $event)"
        />
      </UFormField>
    </template>

    <!-- Protect -->
    <template v-else-if="operation.key === 'protect'">
      <div class="grid gap-4 sm:grid-cols-2">
        <UFormField label="Password" hint="Needed to open the PDF">
          <UInput
            :model-value="password"
            :type="showPassword ? 'text' : 'password'"
            autocomplete="off"
            class="w-full"
            @update:model-value="set('password', $event)"
          >
            <template #trailing>
              <UButton
                color="neutral"
                variant="link"
                size="xs"
                :icon="showPassword ? 'i-lucide-eye-off' : 'i-lucide-eye'"
                :aria-label="showPassword ? 'Hide password' : 'Show password'"
                @click="showPassword = !showPassword"
              />
            </template>
          </UInput>
        </UFormField>
        <UFormField
          label="Confirm password"
          :error="passwordMismatch ? 'The passwords do not match' : undefined"
        >
          <UInput
            v-model="confirmPassword"
            :type="showPassword ? 'text' : 'password'"
            autocomplete="off"
            class="w-full"
          />
        </UFormField>
      </div>

      <UFormField
        label="Permissions"
        hint="Most PDF readers honour these, but they are not a guarantee"
      >
        <div class="flex flex-col gap-2 sm:flex-row sm:gap-6">
          <UCheckbox
            :model-value="options.allowPrinting as boolean"
            label="Allow printing"
            @update:model-value="set('allowPrinting', $event === true)"
          />
          <UCheckbox
            :model-value="options.allowCopying as boolean"
            label="Allow copying text and images"
            @update:model-value="set('allowCopying', $event === true)"
          />
        </div>
      </UFormField>

      <p class="flex items-start gap-2 text-xs leading-relaxed text-ink-muted">
        <UIcon name="i-lucide-key-round" class="mt-0.5 size-3.5 shrink-0 text-accent-ink" />
        Encrypted with AES-256. PDFFlow never stores your password and cannot
        recover it, so keep it somewhere safe.
      </p>
    </template>

    <!-- Unlock -->
    <template v-else-if="operation.key === 'unlock'">
      <UFormField
        label="Password"
        hint="The password that opens the PDF, or its owner password"
      >
        <UInput
          :model-value="password"
          :type="showPassword ? 'text' : 'password'"
          autocomplete="off"
          class="w-full sm:max-w-sm"
          @update:model-value="set('password', $event)"
        >
          <template #trailing>
            <UButton
              color="neutral"
              variant="link"
              size="xs"
              :icon="showPassword ? 'i-lucide-eye-off' : 'i-lucide-eye'"
              :aria-label="showPassword ? 'Hide password' : 'Show password'"
              @click="showPassword = !showPassword"
            />
          </template>
        </UInput>
      </UFormField>
      <p class="flex items-start gap-2 text-xs leading-relaxed text-ink-muted">
        <UIcon name="i-lucide-shield-check" class="mt-0.5 size-3.5 shrink-0 text-accent-ink" />
        Used once to decrypt your file, then discarded. It is never stored.
      </p>
    </template>

    <!-- Watermark -->
    <div
      v-else-if="operation.key === 'watermark'"
      class="grid gap-6 sm:grid-cols-[minmax(0,1fr)_200px] lg:grid-cols-[minmax(0,1fr)_240px]"
    >
      <div class="space-y-5">
        <template v-if="options.mode === 'text'">
          <UFormField label="Text" :error="watermarkTextProblem ?? undefined">
            <UInput
              :model-value="watermarkText"
              maxlength="100"
              class="w-full"
              @update:model-value="set('text', $event)"
            />
          </UFormField>
          <UFormField label="Colour">
            <div class="flex flex-wrap gap-2">
              <button
                v-for="color in WATERMARK_COLORS_LIST"
                :key="color.value"
                type="button"
                class="flex items-center gap-2 rounded-md border px-3 py-1.5 text-sm transition-colors"
                :class="options.color === color.value
                  ? 'border-accent-500 bg-accent-500/10 text-ink'
                  : 'border-hairline text-ink-muted hover:border-hairline-strong'"
                :aria-pressed="options.color === color.value"
                @click="set('color', color.value)"
              >
                <span class="size-3 rounded-full" :class="color.swatch" />
                {{ color.label }}
              </button>
            </div>
          </UFormField>
        </template>
        <p v-else class="flex items-start gap-2 text-sm text-ink-muted">
          <UIcon name="i-lucide-image" class="mt-0.5 size-4 shrink-0 text-accent-ink" />
          Stamping the image you uploaded with the PDF.
        </p>

        <!-- Wraps rather than forcing columns: the button rows have fixed
             widths and would overlap in a narrow options panel. -->
        <div class="flex flex-wrap gap-x-8 gap-y-5">
          <UFormField label="Size">
            <div class="flex gap-2">
              <UButton
                v-for="size in WATERMARK_SIZES"
                :key="size.value"
                :color="options.size === size.value ? 'primary' : 'neutral'"
                :variant="options.size === size.value ? 'solid' : 'outline'"
                size="sm"
                @click="set('size', size.value)"
              >
                {{ size.label }}
              </UButton>
            </div>
          </UFormField>
          <UFormField label="Angle">
            <div class="flex gap-2">
              <UButton
                v-for="angle in [{ value: 45, label: 'Diagonal' }, { value: 0, label: 'Level' }]"
                :key="angle.value"
                :color="options.angle === angle.value ? 'primary' : 'neutral'"
                :variant="options.angle === angle.value ? 'solid' : 'outline'"
                size="sm"
                @click="set('angle', angle.value)"
              >
                {{ angle.label }}
              </UButton>
            </div>
          </UFormField>
          <UFormField label="Layout">
            <div class="flex gap-2">
              <UButton
                v-for="layout in [{ value: 'center', label: 'Centred' }, { value: 'tile', label: 'Tiled' }]"
                :key="layout.value"
                :color="options.layout === layout.value ? 'primary' : 'neutral'"
                :variant="options.layout === layout.value ? 'solid' : 'outline'"
                size="sm"
                @click="set('layout', layout.value)"
              >
                {{ layout.label }}
              </UButton>
            </div>
          </UFormField>
          <UFormField
            class="w-48"
            :label="`Opacity · ${Math.round((options.opacity as number ?? 0.3) * 100)}%`"
          >
            <USlider
              :model-value="Math.round((options.opacity as number ?? 0.3) * 100)"
              :min="5"
              :max="100"
              :step="5"
              class="pt-2"
              @update:model-value="set('opacity', ($event as number) / 100)"
            />
          </UFormField>
        </div>

        <UFormField label="Pages" hint="Leave blank to stamp every page">
          <UInput
            :model-value="(options.pages as string) ?? ''"
            placeholder="e.g. 1-3,7"
            class="w-full sm:max-w-xs"
            @update:model-value="set('pages', $event)"
          />
        </UFormField>

        <p
          v-if="options.mode === 'text'"
          class="flex items-start gap-2 text-xs leading-relaxed text-ink-muted"
        >
          <UIcon name="i-lucide-info" class="mt-0.5 size-3.5 shrink-0 text-accent-ink" />
          To stamp a logo instead, start over and upload the PDF together with a PNG, JPG or WEBP image.
        </p>
      </div>

      <WatermarkPreview
        :pdf="watermarkPdf"
        :image="watermarkImage"
        :mode="(options.mode as 'text' | 'image') ?? 'text'"
        :text="watermarkText"
        :color="(options.color as WatermarkColor) ?? 'gray'"
        :size="(options.size as WatermarkSize) ?? 'medium'"
        :opacity="(options.opacity as number) ?? 0.3"
        :angle="(options.angle as WatermarkAngle) ?? 45"
        :layout="(options.layout as WatermarkLayout) ?? 'center'"
      />
    </div>

    <!-- Extract images -->
    <template v-else-if="operation.key === 'extract_images'">
      <UFormField label="Format">
        <div class="grid gap-2 sm:grid-cols-2">
          <button
            v-for="format in [
              { value: 'original', label: 'Original quality', hint: 'JPEGs come out exactly as stored; others as PNG' },
              { value: 'png', label: 'All PNG', hint: 'One lossless format for everything' },
            ]"
            :key="format.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.format === format.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('format', format.value)"
          >
            <span class="block font-medium text-ink">{{ format.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ format.hint }}</span>
          </button>
        </div>
      </UFormField>
      <UCheckbox
        :model-value="options.skipSmall as boolean"
        label="Skip tiny images"
        description="Leaves out icons, bullets and rules under 32 pixels"
        @update:model-value="set('skipSmall', $event === true)"
      />
      <UFormField label="Pages" hint="Leave blank to search every page">
        <UInput
          :model-value="(options.pages as string) ?? ''"
          placeholder="e.g. 1-3,7"
          class="w-full sm:max-w-xs"
          @update:model-value="set('pages', $event)"
        />
      </UFormField>
    </template>

    <!-- Page numbers -->
    <template v-else-if="operation.key === 'page_numbers'">
      <UFormField label="Position">
        <div class="grid grid-cols-3 gap-2">
          <button
            v-for="pos in PAGE_NUMBER_POSITIONS"
            :key="pos.value"
            type="button"
            class="rounded-md border px-3 py-2.5 text-center text-sm font-medium transition-colors duration-200"
            :class="options.position === pos.value
              ? 'border-accent-500 bg-accent-500/10 text-ink'
              : 'border-hairline text-ink-muted hover:border-hairline-strong hover:text-ink'"
            @click="set('position', pos.value)"
          >
            {{ pos.label }}
          </button>
        </div>
      </UFormField>

      <UFormField label="Format">
        <div class="grid gap-2 sm:grid-cols-3">
          <button
            v-for="fmt in PAGE_NUMBER_FORMATS"
            :key="fmt.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.format === fmt.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('format', fmt.value)"
          >
            <span class="block font-medium text-ink">{{ fmt.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ fmt.hint }}</span>
          </button>
        </div>
      </UFormField>

      <div class="grid gap-4 sm:grid-cols-2">
        <UFormField label="Text size">
          <div class="flex flex-wrap gap-2">
            <button
              v-for="size in PAGE_NUMBER_SIZES"
              :key="size.value"
              type="button"
              class="rounded-md border px-3 py-2 text-sm font-medium transition-colors duration-200"
              :class="options.fontSize === size.value
                ? 'border-accent-500 bg-accent-500/10 text-ink'
                : 'border-hairline text-ink-muted hover:border-hairline-strong hover:text-ink'"
              @click="set('fontSize', size.value)"
            >
              {{ size.label }}
            </button>
          </div>
        </UFormField>

        <UFormField
          label="Start numbering at"
          :error="startAtProblem ?? undefined"
        >
          <UInput
            type="number"
            min="1"
            max="99999"
            :model-value="String(options.startAt ?? 1)"
            class="w-full sm:max-w-[140px]"
            @update:model-value="setStartAt($event)"
          />
        </UFormField>
      </div>

      <UFormField label="Pages" hint="Leave blank to number every page (e.g. 2-10 to skip a cover)">
        <UInput
          :model-value="(options.pages as string) ?? ''"
          placeholder="e.g. 2-10"
          class="w-full sm:max-w-xs"
          @update:model-value="set('pages', $event)"
        />
      </UFormField>
    </template>

    <!-- Sign PDF -->
    <SignaturePlacer
      v-else-if="operation.key === 'sign'"
      :pdf="file ?? null"
      :page-count="pageCount ?? 1"
      :page="(options.page as number) ?? 1"
      :x="(options.x as number) ?? 0.62"
      :y="(options.y as number) ?? 0.80"
      :width="(options.width as number) ?? 0.26"
      :signature-data-url="(options.signatureDataUrl as string) ?? ''"
      @update="patchOptions"
    />

    <!-- OCR PDF -->
    <template v-else-if="operation.key === 'ocr'">
      <UFormField label="Document language">
        <div class="flex flex-wrap gap-2">
          <button
            v-for="lang in OCR_LANGUAGES"
            :key="lang.value"
            type="button"
            class="rounded-md border px-3 py-2 text-sm font-medium transition-colors duration-200"
            :class="options.language === lang.value
              ? 'border-accent-500 bg-accent-500/10 text-ink'
              : 'border-hairline text-ink-muted hover:border-hairline-strong hover:text-ink'"
            @click="set('language', lang.value)"
          >
            {{ lang.label }}
          </button>
        </div>
      </UFormField>

      <UFormField label="OCR mode">
        <div class="grid gap-2 sm:grid-cols-3">
          <button
            v-for="ocrMode in OCR_MODES"
            :key="ocrMode.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.mode === ocrMode.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('mode', ocrMode.value)"
          >
            <span class="block font-medium text-ink">{{ ocrMode.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ ocrMode.hint }}</span>
          </button>
        </div>
      </UFormField>

      <UCheckbox
        :model-value="options.deskew as boolean"
        label="Deskew crooked scans"
        description="Straightens slightly tilted scanned pages before recognizing text"
        @update:model-value="set('deskew', $event === true)"
      />
    </template>

    <!-- Redact PDF -->
    <RedactionEditor
      v-else-if="operation.key === 'redact'"
      :pdf="file ?? null"
      :page-count="pageCount ?? 1"
      :regions="(options.regions as RedactionRegion[]) ?? []"
      :patterns="(options.patterns as string[]) ?? []"
      :terms="(options.terms as string[]) ?? []"
      :fill-color="(options.fillColor as 'black' | 'white') ?? 'black'"
      @update="patchOptions"
    />

    <!-- Pipeline -->
    <PipelineBuilder
      v-else-if="operation.key === 'pipeline'"
      :steps="(options.steps as PipelineStep[]) ?? []"
      @update:steps="set('steps', $event)"
    />

    <!-- PDF to Word -->
    <template v-else-if="operation.key === 'pdf_to_word'">
      <UCheckbox
        :model-value="options.includeImages as boolean"
        label="Include embedded images"
        description="Preserves figures and photos inside the generated .docx file"
        @update:model-value="set('includeImages', $event === true)"
      />
      <UFormField label="Pages" hint="Leave blank to convert every page">
        <UInput
          :model-value="(options.pages as string) ?? ''"
          placeholder="e.g. 1-5"
          class="w-full sm:max-w-xs"
          @update:model-value="set('pages', $event)"
        />
      </UFormField>
    </template>

    <!-- PDF to Markdown / Text -->
    <template v-else-if="operation.key === 'pdf_to_text'">
      <UFormField label="Output format">
        <div class="grid gap-2 sm:grid-cols-2">
          <button
            v-for="fmt in [
              { value: 'markdown', label: 'Markdown (.md)', hint: 'Preserves headings, bold, italics and lists — ideal for LLMs & notes' },
              { value: 'text', label: 'Plain text (.txt)', hint: 'Clean reading-order text without formatting' },
            ]"
            :key="fmt.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.format === fmt.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('format', fmt.value)"
          >
            <span class="block font-medium text-ink">{{ fmt.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ fmt.hint }}</span>
          </button>
        </div>
      </UFormField>
      <UCheckbox
        :model-value="options.includePageBreaks as boolean"
        label="Include page separators"
        description="Inserts page markers between pages in multi-page documents"
        @update:model-value="set('includePageBreaks', $event === true)"
      />
      <UFormField label="Pages" hint="Leave blank to extract every page">
        <UInput
          :model-value="(options.pages as string) ?? ''"
          placeholder="e.g. 1-5"
          class="w-full sm:max-w-xs"
          @update:model-value="set('pages', $event)"
        />
      </UFormField>
    </template>

    <!-- Compare PDF -->
    <template v-else-if="operation.key === 'compare'">
      <UFormField label="Comparison mode">
        <div class="grid gap-2 sm:grid-cols-3">
          <button
            v-for="cmpMode in [
              { value: 'both', label: 'Text + Visual', hint: 'Word highlights plus visual diff for scans & images' },
              { value: 'text', label: 'Text only', hint: 'Fast word-level red/green diff highlights' },
              { value: 'visual', label: 'Visual pixels', hint: 'Amber overlay on every visually changed pixel' },
            ]"
            :key="cmpMode.value"
            type="button"
            class="rounded-md border p-3 text-left transition-colors duration-200"
            :class="options.mode === cmpMode.value
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-hairline hover:border-hairline-strong'"
            @click="set('mode', cmpMode.value)"
          >
            <span class="block font-medium text-ink">{{ cmpMode.label }}</span>
            <span class="mt-0.5 block text-xs leading-snug text-ink-muted">{{ cmpMode.hint }}</span>
          </button>
        </div>
      </UFormField>
      <p class="flex items-start gap-2 text-xs leading-relaxed text-ink-muted">
        <UIcon name="i-lucide-info" class="mt-0.5 size-3.5 shrink-0 text-accent-ink" />
        File 1 is treated as the original and File 2 as the revised document. Drag files in the sidebar to swap them.
      </p>
    </template>

    <!-- Strip metadata -->
    <p v-else-if="operation.key === 'strip_metadata'" class="text-sm leading-relaxed text-ink-muted">
      Removes author, creator, timestamps, hidden XMP metadata streams and incremental edit history. No options needed — just run it.
    </p>

    <!-- Organize pages -->
    <PageOrganizer
      v-else-if="operation.key === 'organize'"
      :model-value="(options.pages as OrganizedPage[]) ?? []"
      :file="file"
      @update:model-value="set('pages', $event)"
    />

    <p v-else class="text-sm text-ink-muted">
      This tool has no options — just run it.
    </p>
  </div>
</template>
