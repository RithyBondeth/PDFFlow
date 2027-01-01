import type { Job, JobStatus } from '~/types/api'

interface StreamState {
  status: JobStatus
  progress: number
  stage: string | null
  errorMessage: string | null
  outputFilename: string | null
  outputSize: number | null
  result: Record<string, unknown>
}

const STAGE_LABELS: Record<string, string> = {
  queued: 'Waiting for a worker…',
  preparing: 'Preparing your document…',
  merging: 'Merging pages…',
  splitting: 'Splitting pages…',
  optimizing: 'Optimising…',
  cleaning: 'Stripping metadata…',
  redacting: 'Redacting document…',
  stamping: 'Stamping pages…',
  converting: 'Converting…',
  comparing: 'Comparing documents…',
  encrypting: 'Encrypting…',
  ocr: 'Running OCR…',
  writing: 'Generating result…',
  finishing: 'Almost done…',
}

const STATUS_LABELS: Record<string, string> = {
  completed: 'Ready to download',
  failed: 'That did not work',
  expired: 'This job has expired',
}

/**
 * Follows a job over Server-Sent Events, falling back to polling if the
 * stream cannot be established (older proxies, restrictive networks).
 */
export function useJobStream() {
  const api = useApi()

  const state = reactive<StreamState>({
    status: 'pending',
    progress: 0,
    stage: 'queued',
    errorMessage: null,
    outputFilename: null,
    outputSize: null,
    result: {},
  })

  let source: EventSource | null = null
  let pollTimer: ReturnType<typeof setInterval> | null = null

  const isTerminal = computed(
    () => state.status === 'completed' || state.status === 'failed' || state.status === 'expired',
  )

  // Status wins once the job is over. The completed event does not always carry
  // a matching stage, so reading the stage alone left finished jobs showing
  // "Almost done…" next to their own download button.
  const label = computed(() => {
    if (isTerminal.value) {
      return STATUS_LABELS[state.status] ?? 'Finished'
    }
    if (state.stage?.startsWith('step ')) {
      return `Running pipeline (${state.stage})…`
    }
    return STAGE_LABELS[state.stage ?? ''] ?? 'Working on your document…'
  })

  function apply(data: Record<string, any>) {
    if (data.status) state.status = data.status
    if (typeof data.progress === 'number') state.progress = data.progress
    if ('stage' in data) state.stage = data.stage
    if (data.errorMessage) state.errorMessage = data.errorMessage
    if (data.outputFilename) state.outputFilename = data.outputFilename
    if (typeof data.outputSize === 'number') state.outputSize = data.outputSize
    Object.assign(state.result, data)
  }

  function stop() {
    source?.close()
    source = null
    if (pollTimer) clearInterval(pollTimer)
    pollTimer = null
  }

  function startPolling(jobId: string) {
    if (pollTimer) return
    pollTimer = setInterval(async () => {
      try {
        const job: Job = await api.getJob(jobId)
        apply(job as unknown as Record<string, unknown>)
        if (isTerminal.value) stop()
      } catch {
        stop()
      }
    }, 1500)
  }

  function reset() {
    stop()
    Object.assign(state, {
      status: 'pending',
      progress: 0,
      stage: 'queued',
      errorMessage: null,
      outputFilename: null,
      outputSize: null,
      result: {},
    })
  }

  function start(jobId: string) {
    reset()

    source = new EventSource(api.eventsUrl(jobId))
    for (const name of ['job_created', 'job_progress', 'job_completed', 'job_failed']) {
      source.addEventListener(name, (event) => {
        apply(JSON.parse((event as MessageEvent).data))
        if (isTerminal.value) stop()
      })
    }
    source.onerror = () => {
      // The browser retries SSE on its own, but if the connection never
      // succeeds we would spin silently — polling is the safe fallback.
      if (!isTerminal.value) startPolling(jobId)
    }
  }

  onScopeDispose(stop)

  return { state, label, isTerminal, start, stop, reset }
}
