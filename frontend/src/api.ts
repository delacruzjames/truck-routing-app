export type LatLon = [number, number]

export interface Place {
  name: string
  lat: number
  lon: number
}

export interface RouteOption {
  id: string
  distance_miles: number
  duration_s: number
  geometry: LatLon[]
}

export interface RouteOptionsResponse {
  origin: Place
  destination: Place
  routes: RouteOption[]
}

function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === 'object') {
    const values = Object.values(body as Record<string, unknown>).flat()
    if (values.length) return values.map(String).join(' ')
  }
  return `Request failed (${status})`
}

export async function fetchRouteOptions(origin: string, destination: string): Promise<RouteOptionsResponse> {
  const res = await fetch('/api/routes/options', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ origin, destination }),
  })
  const body = await res.json().catch(() => null)
  if (!res.ok) throw new Error(errorMessage(body, res.status))
  return body as RouteOptionsResponse
}

export function formatDuration(seconds: number): string {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.round((seconds % 3600) / 60)
  return hours ? `${hours} h ${minutes} min` : `${minutes} min`
}
