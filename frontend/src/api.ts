import type { RiskLevel } from './constants'

export type LatLon = [number, number]

export const INTERVAL_OPTIONS = [10, 25, 50] as const
export type IntervalMiles = (typeof INTERVAL_OPTIONS)[number]

export interface Place {
  name: string
  lat: number
  lon: number
}

export interface WeatherSample {
  time: string
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
}

export interface CheckpointRisk {
  level: RiskLevel
  score: number
  wind: RiskLevel
  rain: RiskLevel
  snow: RiskLevel
  reasons: string[]
}

export interface Checkpoint {
  index: number
  mile: number
  lat: number
  lon: number
  eta: string
  elapsed_s: number
  segment_miles: number
  weather: WeatherSample
  risk: CheckpointRisk
}

export interface RouteSummary {
  miles_by_level: Record<RiskLevel, number>
  severe_miles: number
  high_miles: number
  no_travel_miles: number
  average_risk: number
  worst_level: RiskLevel
}

export interface RiskSegment {
  level: RiskLevel
  geometry: LatLon[]
}

export interface RouteOption {
  id: string
  distance_miles: number
  duration_s: number
  geometry: LatLon[]
  risk_segments: RiskSegment[]
  summary: RouteSummary
  rank: number
  recommended: boolean
  checkpoints: Checkpoint[]
}

export interface Recommendation {
  route_id: string
  ranking: string[]
  reason: string
  warning: string | null
}

export interface TripPlan {
  departure_time: string
  interval_miles: IntervalMiles
  load_lb: number
  origin: Place
  destination: Place
  recommendation: Recommendation
  routes: RouteOption[]
}

export interface TripRequest {
  origin: string
  destination: string
  departureTime: Date
  intervalMiles: IntervalMiles
  loadLb: number
}

function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === 'object') {
    const values = Object.values(body as Record<string, unknown>).flat()
    if (values.length) return values.map(String).join(' ')
  }
  return `Request failed (${status})`
}

export interface Heatmap {
  spacing_miles: number
  /** Forecast hours; index 0 is the departure hour. */
  hours: string[]
  points: LatLon[]
  /** risk[hour][point], 0 = Low ... 4 = No Travel, load-adjusted. */
  risk: number[][]
  wind_mph: number[][]
}

async function postJson<T>(url: string, payload: object, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new Error(errorMessage(body, res.status))
  return body as T
}

function tripPayload(trip: TripRequest) {
  return {
    origin: trip.origin,
    destination: trip.destination,
    departure_time: trip.departureTime.toISOString(),
    load_lb: trip.loadLb,
  }
}

export function fetchTripPlan(trip: TripRequest): Promise<TripPlan> {
  return postJson('/api/routes/plan', { ...tripPayload(trip), interval_miles: trip.intervalMiles })
}

export function fetchHeatmap(trip: TripRequest, signal?: AbortSignal): Promise<Heatmap> {
  return postJson('/api/weather/heatmap', tripPayload(trip), signal)
}

export function formatDuration(seconds: number): string {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.round((seconds % 3600) / 60)
  return hours ? `${hours} h ${minutes} min` : `${minutes} min`
}

const etaFormat = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  hour: 'numeric',
  minute: '2-digit',
})

export function formatEta(iso: string): string {
  return etaFormat.format(new Date(iso))
}

/** Value for an <input type="datetime-local">, in the browser's timezone. */
export function toDateTimeLocal(date: Date): string {
  const local = new Date(date.getTime() - date.getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}
