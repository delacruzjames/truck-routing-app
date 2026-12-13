import type { LatLon, RouteOption } from './api'

/** Where the truck is on `route` at `time`, interpolated between checkpoint ETAs. */
export function truckPosition(route: RouteOption, time: Date): LatLon | null {
  const t = time.getTime()
  const checkpoints = route.checkpoints
  if (!checkpoints.length) return null
  const first = checkpoints[0]
  const last = checkpoints[checkpoints.length - 1]
  if (t <= Date.parse(first.eta)) return [first.lat, first.lon]
  if (t >= Date.parse(last.eta)) return [last.lat, last.lon]

  for (let i = 1; i < checkpoints.length; i++) {
    const a = checkpoints[i - 1]
    const b = checkpoints[i]
    const ta = Date.parse(a.eta)
    const tb = Date.parse(b.eta)
    if (t <= tb) {
      const f = tb > ta ? (t - ta) / (tb - ta) : 0
      return [a.lat + (b.lat - a.lat) * f, a.lon + (b.lon - a.lon) * f]
    }
  }
  return [last.lat, last.lon]
}
