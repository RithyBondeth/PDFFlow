<script setup lang="ts">
/**
 * One-click PDF pipeline builder.
 *
 * Offers curated preset recipes (Share Safely, Clean & Compress, Review Copy,
 * Clean Scan) and lets users assemble, reorder, and configure up to 6 steps
 * that execute in a single server job.
 */
export interface PipelineStep {
  operation: 'strip_metadata' | 'compress' | 'rotate' | 'page_numbers' | 'watermark' | 'ocr' | 'protect'
  options: Record<string, unknown>
}

const props = defineProps<{
  steps: PipelineStep[]
}>()

const emit = defineEmits<{
  'update:steps': [steps: PipelineStep[]]
}>()

const MAX_STEPS = 6

const STEP_META: Record<PipelineStep['operation'], { label: string; icon: string; defaults: () => Record<string, unknown> }> = {
  strip_metadata: {
    label: 'Strip Metadata',
    icon: 'i-lucide-eraser',
    defaults: () => ({}),
  },
  compress: {
    label: 'Compress PDF',
    icon: 'i-lucide-minimize-2',
    defaults: () => ({ level: 'medium' }),
  },
  rotate: {
    label: 'Rotate PDF',
    icon: 'i-lucide-rotate-cw',
    defaults: () => ({ angle: 90, pages: '' }),
  },
  page_numbers: {
    label: 'Page Numbers',
    icon: 'i-lucide-hash',
    defaults: () => ({ position: 'bottom_center', format: 'page_of_total', fontSize: 11, startAt: 1, pages: '' }),
  },
  watermark: {
    label: 'Watermark PDF',
    icon: 'i-lucide-stamp',
    defaults: () => ({ mode: 'text', text: 'CONFIDENTIAL', color: 'gray', size: 'medium', opacity: 0.25, angle: 45, layout: 'center', pages: '' }),
  },
  ocr: {
    label: 'OCR PDF',
    icon: 'i-lucide-scan-text',
    defaults: () => ({ language: 'eng', mode: 'skip_text', deskew: true }),
  },
  protect: {
    label: 'Protect PDF',
    icon: 'i-lucide-lock',
    defaults: () => ({ password: '', allowPrinting: true, allowCopying: true }),
  },
}

const ADDABLE_STEPS = Object.entries(STEP_META).map(([key, meta]) => ({
  operation: key as PipelineStep['operation'],
  label: meta.label,
  icon: meta.icon,
}))

const RECIPES: { id: string; name: string; summary: string; build: () => PipelineStep[] }[] = [
  {
    id: 'clean-compress',
    name: 'Clean & Compress',
    summary: 'Strip Metadata → Compress',
    build: () => [
      { operation: 'strip_metadata', options: {} },
      { operation: 'compress', options: { level: 'medium' } },
    ],
  },
  {
    id: 'share-safely',
    name: 'Share Safely',
    summary: 'Strip Metadata → Compress → Protect',
    build: () => [
      { operation: 'strip_metadata', options: {} },
      { operation: 'compress', options: { level: 'medium' } },
      { operation: 'protect', options: { password: '', allowPrinting: true, allowCopying: false } },
    ],
  },
  {
    id: 'review-copy',
    name: 'Review Copy',
    summary: 'Page Numbers → Watermark',
    build: () => [
      { operation: 'page_numbers', options: { position: 'bottom_center', format: 'page_word_of_total', fontSize: 11, startAt: 1, pages: '' } },
      { operation: 'watermark', options: { mode: 'text', text: 'DRAFT', color: 'gray', size: 'medium', opacity: 0.25, angle: 45, layout: 'center', pages: '' } },
    ],
  },
  {
    id: 'clean-scan',
    name: 'Clean Scan',
    summary: 'OCR → Strip Metadata → Compress',
    build: () => [
      { operation: 'ocr', options: { language: 'eng', mode: 'skip_text', deskew: true } },
      { operation: 'strip_metadata', options: {} },
      { operation: 'compress', options: { level: 'medium' } },
    ],
  },
]

function normalizeOrder(list: PipelineStep[]): PipelineStep[] {
  // Protect PDF encrypts the output, so it must always be the final step.
  const withoutProtect = list.filter((s) => s.operation !== 'protect')
  const protectStep = list.find((s) => s.operation === 'protect')
  return protectStep ? [...withoutProtect, protectStep] : withoutProtect
}

function applyRecipe(recipe: (typeof RECIPES)[number]) {
  emit('update:steps', recipe.build())
}

function addStep(operation: PipelineStep['operation']) {
  if (props.steps.length >= MAX_STEPS) return
  if (operation === 'protect' && props.steps.some((s) => s.operation === 'protect')) return
  const next = normalizeOrder([
    ...props.steps,
    { operation, options: STEP_META[operation].defaults() },
  ])
  emit('update:steps', next)
}

function removeStep(index: number) {
  emit('update:steps', props.steps.filter((_, i) => i !== index))
}

function moveStep(index: number, delta: -1 | 1) {
  const target = index + delta
  if (target < 0 || target >= props.steps.length) return
  const next = [...props.steps]
  const [item] = next.splice(index, 1)
  if (!item) return
  next.splice(target, 0, item)
  emit('update:steps', normalizeOrder(next))
}

function updateStepOption(index: number, key: string, value: unknown) {
  const next = props.steps.map((step, i) =>
    i === index ? { ...step, options: { ...step.options, [key]: value } } : step,
  )
  emit('update:steps', next)
}
</script>

<template>
  <div class="space-y-5">
    <!-- Preset recipes -->
    <UFormField label="One-click recipes">
      <div class="grid gap-2 sm:grid-cols-2">
        <button
          v-for="recipe in RECIPES"
          :key="recipe.id"
          type="button"
          class="rounded-md border border-hairline p-3 text-left transition-colors duration-200 hover:border-accent-500 hover:bg-accent-500/[0.04]"
          @click="applyRecipe(recipe)"
        >
          <span class="block text-sm font-medium text-ink">{{ recipe.name }}</span>
          <span class="mt-0.5 block font-data text-[11px] text-ink-muted">{{ recipe.summary }}</span>
        </button>
      </div>
    </UFormField>

    <!-- Ordered steps -->
    <div class="space-y-2.5">
      <div class="flex items-center justify-between">
        <span class="font-data text-xs uppercase tracking-[0.16em] text-ink-faint">
          Steps ({{ steps.length }} / {{ MAX_STEPS }})
        </span>
      </div>

      <ol v-if="steps.length" class="space-y-2.5">
        <li
          v-for="(step, index) in steps"
          :key="`${step.operation}-${index}`"
          class="rounded-md border border-hairline p-3.5"
        >
          <div class="flex items-center gap-2.5">
            <span class="font-data flex size-5 shrink-0 items-center justify-center rounded bg-accent-500/15 text-[11px] font-medium text-accent-ink">
              {{ index + 1 }}
            </span>
            <UIcon :name="STEP_META[step.operation].icon" class="size-4 text-ink-muted" />
            <span class="text-sm font-medium text-ink">{{ STEP_META[step.operation].label }}</span>
            <div class="ml-auto flex items-center gap-1">
              <UButton
                size="xs"
                color="neutral"
                variant="ghost"
                icon="i-lucide-chevron-up"
                aria-label="Move step up"
                :disabled="index === 0 || step.operation === 'protect'"
                @click="moveStep(index, -1)"
              />
              <UButton
                size="xs"
                color="neutral"
                variant="ghost"
                icon="i-lucide-chevron-down"
                aria-label="Move step down"
                :disabled="index === steps.length - 1 || steps[index + 1]?.operation === 'protect'"
                @click="moveStep(index, 1)"
              />
              <UButton
                size="xs"
                color="neutral"
                variant="ghost"
                icon="i-lucide-x"
                aria-label="Remove step"
                @click="removeStep(index)"
              />
            </div>
          </div>

          <!-- Compact per-step inline options -->
          <div v-if="step.operation === 'compress'" class="mt-3 flex flex-wrap gap-1.5">
            <UButton
              v-for="lvl in ['low', 'medium', 'high']"
              :key="lvl"
              size="xs"
              :color="step.options.level === lvl ? 'primary' : 'neutral'"
              :variant="step.options.level === lvl ? 'solid' : 'outline'"
              @click="updateStepOption(index, 'level', lvl)"
            >
              {{ lvl.charAt(0).toUpperCase() + lvl.slice(1) }}
            </UButton>
          </div>

          <div v-else-if="step.operation === 'rotate'" class="mt-3 flex flex-wrap gap-1.5">
            <UButton
              v-for="angle in [90, 180, 270]"
              :key="angle"
              size="xs"
              :color="step.options.angle === angle ? 'primary' : 'neutral'"
              :variant="step.options.angle === angle ? 'solid' : 'outline'"
              @click="updateStepOption(index, 'angle', angle)"
            >
              {{ angle }}°
            </UButton>
          </div>

          <div v-else-if="step.operation === 'page_numbers'" class="mt-3 flex flex-wrap gap-2">
            <UButton
              v-for="pos in [
                { value: 'bottom_center', label: 'Bottom center' },
                { value: 'bottom_right', label: 'Bottom right' },
                { value: 'top_right', label: 'Top right' },
              ]"
              :key="pos.value"
              size="xs"
              :color="step.options.position === pos.value ? 'primary' : 'neutral'"
              :variant="step.options.position === pos.value ? 'solid' : 'outline'"
              @click="updateStepOption(index, 'position', pos.value)"
            >
              {{ pos.label }}
            </UButton>
          </div>

          <div v-else-if="step.operation === 'watermark'" class="mt-3 flex flex-wrap items-center gap-2">
            <UInput
              size="sm"
              :model-value="(step.options.text as string) ?? ''"
              placeholder="Watermark text"
              maxlength="100"
              class="w-48"
              @update:model-value="updateStepOption(index, 'text', $event)"
            />
            <UButton
              v-for="layout in ['center', 'tile']"
              :key="layout"
              size="xs"
              :color="step.options.layout === layout ? 'primary' : 'neutral'"
              :variant="step.options.layout === layout ? 'solid' : 'outline'"
              @click="updateStepOption(index, 'layout', layout)"
            >
              {{ layout === 'center' ? 'Centered' : 'Tiled' }}
            </UButton>
          </div>

          <div v-else-if="step.operation === 'ocr'" class="mt-3 flex flex-wrap gap-1.5">
            <UButton
              v-for="lang in [
                { value: 'eng', label: 'English' },
                { value: 'khm', label: 'Khmer' },
                { value: 'eng+khm', label: 'Eng + Khmer' },
                { value: 'fra', label: 'French' },
                { value: 'deu', label: 'German' },
                { value: 'spa', label: 'Spanish' },
              ]"
              :key="lang.value"
              size="xs"
              :color="step.options.language === lang.value ? 'primary' : 'neutral'"
              :variant="step.options.language === lang.value ? 'solid' : 'outline'"
              @click="updateStepOption(index, 'language', lang.value)"
            >
              {{ lang.label }}
            </UButton>
          </div>

          <div v-else-if="step.operation === 'protect'" class="mt-3">
            <UInput
              type="password"
              size="sm"
              :model-value="(step.options.password as string) ?? ''"
              placeholder="Password to open the final PDF"
              class="w-full sm:max-w-xs"
              @update:model-value="updateStepOption(index, 'password', $event)"
            />
          </div>
        </li>
      </ol>

      <p v-else class="text-xs text-ink-muted">
        Pick a recipe above or add steps below to build your pipeline.
      </p>
    </div>

    <!-- Add step buttons -->
    <div v-if="steps.length < MAX_STEPS" class="space-y-2">
      <span class="font-data block text-xs uppercase tracking-[0.16em] text-ink-faint">
        Add a step
      </span>
      <div class="flex flex-wrap gap-1.5">
        <UButton
          v-for="item in ADDABLE_STEPS"
          :key="item.operation"
          size="xs"
          color="neutral"
          variant="outline"
          :icon="item.icon"
          :disabled="item.operation === 'protect' && steps.some((s) => s.operation === 'protect')"
          @click="addStep(item.operation)"
        >
          + {{ item.label }}
        </UButton>
      </div>
    </div>
  </div>
</template>
