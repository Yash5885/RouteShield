import type {Analysis, Mode, Place, Timeline} from './types'

const root = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '') + '/api/v1'

type ApiError = {code:string; message:string; details?:Record<string,string[]>}
type Job = {id:string; status:'queued'|'running'|'complete'|'failed'; stage?:string; result?:Analysis; error?:ApiError}

export class RequestError extends Error {
  code: string
  constructor(error: ApiError) {
    const details = error.details && Object.values(error.details).flat().find(value => typeof value === 'string')
    super(details || error.message)
    this.code = error.code
  }
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response
  const timeout = AbortSignal.timeout(80_000)
  const signal = options?.signal ? AbortSignal.any([options.signal,timeout]) : timeout
  try {
    response = await fetch(root + path, {...options,signal})
  } catch (error) {
    if (options?.signal?.aborted) throw error
    throw new Error(timeout.aborted ? 'The RouteShield server took too long to respond. Try again shortly.' :
      'Could not reach the RouteShield server. Check your connection and retry.')
  }
  let payload
  try {
    payload = await response.json()
  } catch {
    throw new Error('The RouteShield server is starting up or unavailable. Try again shortly.')
  }
  if (!response.ok) throw new RequestError(payload.error ?? {code:'request_failed',message:'The server could not complete this request.'})
  return payload as T
}

export function searchPlaces(query:string, signal:AbortSignal) {
  return api<Place[]>(`/geocode/?query=${encodeURIComponent(query)}`, {signal})
}

export function getHealth(signal:AbortSignal) {
  return api<{status:string;live_configured:boolean}>('/health/', {signal})
}

export type TripInput = {
  mode:Mode; origin?:Place|string; destination?:Place|string; timezone?:string;
  departure_time?:string; load_weight_lbs?:number; checkpoint_interval_miles?:number
}

function pollDelay(signal:AbortSignal, milliseconds:number) {
  return new Promise<void>((resolve, reject) => {
    const cancel = () => { window.clearTimeout(timer); reject(signal.reason) }
    const timer = window.setTimeout(() => {
      signal.removeEventListener('abort', cancel)
      resolve()
    }, milliseconds)
    if (signal.aborted) cancel()
    else signal.addEventListener('abort', cancel, {once:true})
  })
}

export async function analyze(input:TripInput, signal:AbortSignal, onStage:(stage:string)=>void) {
  onStage('Submitting trip')
  let job = await api<Job>('/trips/analyze/', {
    method:'POST', body:JSON.stringify(input), headers:{'Content-Type':'application/json'}, signal,
  })
  const started = Date.now()
  while (job.status === 'queued' || job.status === 'running') {
    if (Date.now() - started > 120_000) throw new Error('The analysis timed out. Try a shorter trip or retry shortly.')
    if (job.stage) onStage(job.stage)
    await pollDelay(signal,Date.now()-started>10_000 ? 1200 : 650)
    job = await api<Job>(`/trips/${job.id}/`, {signal})
  }
  if (job.status === 'failed' || !job.result) throw new RequestError(job.error ?? {code:'missing_result',message:'No results were returned. Retry the analysis.'})
  return {id:job.id, result:job.result}
}

export function getTimeline(id:string, signal:AbortSignal) {
  return api<Timeline>(`/trips/${id}/weather/`, {signal})
}
