<script setup lang="ts">
const api = useApi()
const workspace = useWorkspaceStore()
const job = useJobStream()

// noindex, not Disallow. The store is in-memory, so a crawler arriving here
// gets an empty shell that would compete with the landing page for the same
// terms. `follow` still lets link equity pass back out through the nav.
useSeo({
  title: 'Workspace — PDFFlow',
  description: 'Choose a tool and run it against the files you just uploaded.',
  noindex: true,
})

// The store is in-memory by design, so a hard reload has nothing to show.
onMounted(() => {
  if (!workspace.hasFiles) navigateTo('/')
})

const submitting = ref(false)
const continuing = ref(false)
const now = useTimestamp({ interval: 1000 })

const timeLeft = computed(() => {
  void now.value // re-evaluate every tick
  return formatCountdown(workspace.expiresAt)
})

// The same rail the landing page uses to state the 30-minute promise, here
// wired to the actual expiry. This is the one that is literally true.
const burn = computed(() => {
  void now.value
  return burnPercent(workspace.expiresAt)
})

// Reported by ToolOptions for checks that need its local state, such as a
// password matching its confirmation.
const optionsReportValid = ref(true)

const toolOptionsValid = computed(() => {
  if (!optionsReportValid.value) return false
  if (workspace.selectedOperation?.key !== 'organize') return true
  return Array.isArray(workspace.options.pages) && workspace.options.pages.length > 0
})

// Merge and Images to PDF combine files in order. Watermark also takes
// several files, but each has its own role, so there is nothing to order.
const orderMatters = computed(() => {
  const operation = workspace.selectedOperation
  return operation?.ordered ?? operation?.multiFile ?? false
})

const canSubmit = computed(
  () =>
    workspace.selectedOperation !== null &&
    workspace.hasFiles &&
    !submitting.value &&
    !job.isTerminal.value &&
    !workspace.jobId &&
    toolOptionsValid.value,
)

const canContinue = computed(() => {
  if (job.state.status !== 'completed' || !workspace.jobId) return false
  if (job.state.outputFilename) {
    return job.state.outputFilename.toLowerCase().endsWith('.pdf')
  }
  return workspace.selectedOperation?.outputExtension === '.pdf'
})

async function run() {
  const operation = workspace.selectedOperation
  if (!operation) return

  submitting.value = true
  workspace.error = null
  try {
    const created = await api.createJob(
      operation.key,
      workspace.files.map((file) => file.id),
      { ...workspace.options },
    )
    workspace.jobId = created.id
    job.start(created.id)
    // The server has it for the one use it needs; nothing here should keep it.
    if ('password' in workspace.options) {
      const { password: _sent, ...rest } = workspace.options
      workspace.options = rest
    }
    if (Array.isArray(workspace.options.steps)) {
      workspace.options = {
        ...workspace.options,
        steps: workspace.options.steps.map((step: Record<string, unknown>) => {
          const opts = step.options as Record<string, unknown> | undefined
          if (!opts || !('password' in opts)) return step
          const { password: _sent, ...restOpts } = opts
          return { ...step, options: restOpts }
        }),
      }
    }
  } catch (err) {
    workspace.error = (err as Error).message
  } finally {
    submitting.value = false
  }
}

async function continueWithResult() {
  const currentJobId = workspace.jobId
  if (!currentJobId || continuing.value) return

  const previousName = workspace.selectedOperation?.name ?? 'Previous tool'
  continuing.value = true
  workspace.error = null
  try {
    const promoted = await api.continueJob(currentJobId)
    const promotedFile = promoted.files[0]
    // Fetch a browser-local copy so Organize Pages thumbnails and Watermark
    // previews keep working on the chained document without extra server hops.
    const localPreview = promotedFile
      ? await api.fetchResultFile(currentJobId, promotedFile.originalName)
      : null
    job.reset()
    workspace.continueWith(
      promoted.files,
      promoted.availableOperations,
      previousName,
      localPreview ? [localPreview] : [],
    )
  } catch (err) {
    workspace.error = (err as Error).message
  } finally {
    continuing.value = false
  }
}

function startOver() {
  job.reset()
  workspace.reset()
  navigateTo('/')
}

// The heading is a signpost, so it says where you actually are rather than
// telling someone to pick a tool while their finished file sits below it.
const heading = computed(() => {
  if (!workspace.jobId) return 'Pick what to do'
  if (job.state.status === 'completed') return 'Your file is ready'
  if (job.isTerminal.value) return 'That did not work'
  return 'Working on it'
})

const savings = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.percentSaved === 'number'
    ? (result as {
        percentSaved: number
        originalSize: number
        alreadyOptimized: boolean
        imagesRecompressed?: number
      })
    : null
})

/**
 * PDF to Images and Extract Images: how many images came out, and anything
 * that was left out or shrunk on the way.
 */
const rendered = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.imageCount === 'number'
    ? (result as { imageCount: number; downscaledPages?: number; skippedSmall?: number })
    : null
})

const sanitized = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.removedFields === 'number'
    ? (result as { removedFields: number; removedXmp?: boolean })
    : null
})

const numbered = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.numberedPages === 'number'
    ? (result as { numberedPages: number })
    : null
})

const signed = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.signedPage === 'number'
    ? (result as { signedPage: number })
    : null
})

const batchResult = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return result.batch === true && typeof result.fileCount === 'number'
    ? (result as { batch: true; fileCount: number })
    : null
})

const redacted = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.redactions === 'number'
    ? (result as { redactions: number; redactedPages?: number })
    : null
})

const pipelined = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.stepCount === 'number'
    ? (result as { stepCount: number })
    : null
})

const compared = computed(() => {
  const result = job.state.result as Record<string, number | boolean>
  return typeof result.changedPages === 'number' && typeof result.totalPages === 'number'
    ? (result as {
        changedPages: number
        totalPages: number
        wordsAdded?: number
        wordsRemoved?: number
      })
    : null
})
</script>

<template>
  <div class="mx-auto max-w-6xl px-5 py-10 sm:px-6 sm:py-12">
    <div class="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <p class="eyebrow">
          <template v-if="workspace.chain.length">
            Step {{ workspace.chain.length + 1 }} · {{ workspace.chain.join(' → ') }}
          </template>
          <template v-else>Your session</template>
        </p>
        <h1
          class="font-display mt-3 text-3xl font-bold tracking-[-0.02em] text-ink sm:text-4xl"
        >
          {{ heading }}
        </h1>
      </div>
      <UButton
        variant="ghost"
        color="neutral"
        icon="i-lucide-rotate-ccw"
        class="text-ink-muted hover:text-ink"
        @click="startOver"
      >
        Start over
      </UButton>
    </div>

    <!-- The countdown gets its own full-width rail at the top of the page: it
         applies to everything below it, and it is the one number a visitor was
         promised on the way in. -->
    <div v-if="timeLeft" class="panel mb-6 px-5 py-4">
      <TimeFuse :burn="burn" label="Everything here is deleted in" :value="timeLeft" />
    </div>

    <ErrorMessage
      v-if="workspace.error"
      class="mb-6"
      :message="workspace.error"
      @dismiss="workspace.error = null"
    />

    <div class="grid gap-6 lg:grid-cols-[300px_1fr]">
      <!-- Files -->
      <aside class="space-y-3">
        <div class="flex items-baseline gap-3">
          <h2 class="font-data text-xs uppercase tracking-[0.2em] text-ink">
            Files
          </h2>
          <span class="h-px flex-1 bg-hairline" aria-hidden="true" />
          <span class="font-data text-xs tabular-nums text-ink-faint">
            {{ formatBytes(workspace.totalSize) }}
          </span>
        </div>

        <FileList
          :files="workspace.files"
          :reorderable="orderMatters"
          @remove="workspace.removeFile"
          @reorder="workspace.reorder"
        />

        <p v-if="orderMatters" class="text-xs text-ink-faint">
          Drag to set the order the files are combined in.
        </p>
      </aside>

      <!-- Tool + job -->
      <section class="space-y-6">
        <template v-if="!workspace.jobId">
          <div>
            <div class="mb-4 flex items-baseline gap-3">
              <h2 class="font-data text-xs uppercase tracking-[0.2em] text-ink">
                Tools that fit these files
              </h2>
              <span class="h-px flex-1 bg-hairline" aria-hidden="true" />
            </div>
            <div class="grid gap-3 sm:grid-cols-2">
              <ToolCard
                v-for="(operation, index) in workspace.operations"
                :key="operation.key"
                :operation="operation"
                :column="index % 2"
                :selected="workspace.selectedOperation?.key === operation.key"
                @select="workspace.selectOperation"
              />
            </div>
          </div>

          <ToolOptions
            v-if="workspace.selectedOperation"
            v-model="workspace.options"
            v-model:valid="optionsReportValid"
            :operation="workspace.selectedOperation"
            :page-count="workspace.files[0]?.pageCount"
            :file="workspace.localFile(workspace.files[0]?.id)"
            :local-files="workspace.files.map((f) => ({ family: f.family, file: workspace.localFile(f.id) }))"
          />

          <!-- Only a runnable action wears the accent. Until a tool is picked
               this is an outline, so nothing on the page looks pressable that
               isn't. -->
          <UButton
            size="xl"
            :color="canSubmit ? 'primary' : 'neutral'"
            :variant="canSubmit ? 'solid' : 'outline'"
            block
            :loading="submitting"
            :disabled="!canSubmit"
            icon="i-lucide-play"
            @click="run"
          >
            {{ workspace.selectedOperation ? `Run ${workspace.selectedOperation.name}` : 'Pick a tool to continue' }}
          </UButton>
        </template>

        <!-- Job progress -->
        <template v-else>
          <JobStatus
            :status="job.state.status"
            :progress="job.state.progress"
            :label="job.label.value"
            :error-message="job.state.errorMessage"
          />

          <!-- A finished result is the one thing on this page that is allowed to
               look settled, so it gets the good edge. -->
          <div
            v-if="job.state.status === 'completed'"
            class="panel space-y-5 border-good/30 p-5 sm:p-6"
          >
            <div class="flex items-center gap-3">
              <span
                class="flex size-10 shrink-0 items-center justify-center rounded-lg border border-good/35 bg-good/10 text-good"
              >
                <UIcon name="i-lucide-file-check-2" class="size-5" />
              </span>
              <div class="min-w-0">
                <p class="truncate font-medium text-ink">
                  {{ job.state.outputFilename }}
                </p>
                <p class="font-data text-xs tabular-nums text-ink-muted">
                  {{ formatBytes(job.state.outputSize ?? 0) }}
                  <template v-if="savings?.alreadyOptimized">
                    · already optimised, no reduction possible
                  </template>
                  <template v-else-if="savings">
                    · {{ savings.percentSaved }}% smaller than
                    {{ formatBytes(savings.originalSize) }}
                    <template v-if="savings.imagesRecompressed">
                      · {{ savings.imagesRecompressed }}
                      {{ savings.imagesRecompressed === 1 ? 'image' : 'images' }} optimised
                    </template>
                  </template>
                  <template v-else-if="rendered">
                    · {{ rendered.imageCount }} {{ rendered.imageCount === 1 ? 'image' : 'images' }}
                    <template v-if="rendered.downscaledPages">
                      · {{ rendered.downscaledPages }} oversized
                      {{ rendered.downscaledPages === 1 ? 'page was' : 'pages were' }}
                      rendered at a lower resolution
                    </template>
                    <template v-if="rendered.skippedSmall">
                      · {{ rendered.skippedSmall }} tiny
                      {{ rendered.skippedSmall === 1 ? 'image' : 'images' }} skipped
                    </template>
                  </template>
                  <template v-else-if="sanitized">
                    <template v-if="sanitized.removedFields === 0 && !sanitized.removedXmp">
                      · already clean, no metadata found
                    </template>
                    <template v-else>
                      <template v-if="sanitized.removedFields">
                        · {{ sanitized.removedFields }} metadata
                        {{ sanitized.removedFields === 1 ? 'field' : 'fields' }} removed
                      </template>
                      <template v-if="sanitized.removedXmp">
                        · XMP stream removed
                      </template>
                    </template>
                  </template>
                  <template v-else-if="numbered">
                    · {{ numbered.numberedPages }}
                    {{ numbered.numberedPages === 1 ? 'page' : 'pages' }} numbered
                  </template>
                  <template v-else-if="signed">
                    · signed on page {{ signed.signedPage }}
                  </template>
                  <template v-else-if="batchResult">
                    · {{ batchResult.fileCount }} files processed in batch
                  </template>
                  <template v-else-if="redacted">
                    · {{ redacted.redactions }}
                    {{ redacted.redactions === 1 ? 'redaction' : 'redactions' }} applied permanently
                  </template>
                  <template v-else-if="pipelined">
                    · {{ pipelined.stepCount }} pipeline
                    {{ pipelined.stepCount === 1 ? 'step' : 'steps' }} completed
                  </template>
                  <template v-else-if="compared">
                    <template v-if="compared.changedPages === 0">
                      · documents are identical across {{ compared.totalPages }}
                      {{ compared.totalPages === 1 ? 'page' : 'pages' }}
                    </template>
                    <template v-else>
                      · {{ compared.changedPages }} of {{ compared.totalPages }}
                      {{ compared.totalPages === 1 ? 'page' : 'pages' }} changed
                      <template v-if="compared.wordsAdded || compared.wordsRemoved">
                        (+{{ compared.wordsAdded ?? 0 }} / -{{ compared.wordsRemoved ?? 0 }} words)
                      </template>
                    </template>
                  </template>
                </p>
              </div>
            </div>

            <div class="space-y-2.5">
              <UButton
                :to="api.downloadUrl(workspace.jobId)"
                external
                download
                size="xl"
                color="primary"
                block
                icon="i-lucide-download"
              >
                Download result
              </UButton>

              <UButton
                v-if="canContinue"
                size="lg"
                color="neutral"
                variant="outline"
                block
                :loading="continuing"
                :disabled="continuing"
                trailing-icon="i-lucide-arrow-right"
                @click="continueWithResult"
              >
                Continue with this file
              </UButton>
            </div>

            <p class="text-center text-xs text-ink-faint">
              This link stops working in {{ timeLeft }}, when the file is deleted.
            </p>
          </div>

          <UButton
            v-if="job.isTerminal.value"
            variant="ghost"
            color="neutral"
            block
            icon="i-lucide-plus"
            class="text-ink-muted hover:text-ink"
            @click="startOver"
          >
            Work on another file
          </UButton>
        </template>
      </section>
    </div>
  </div>
</template>
