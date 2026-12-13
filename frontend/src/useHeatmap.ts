import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchHeatmap } from './api'
import type { Heatmap, TripRequest } from './api'
import type { HeatmapMetric } from './constants'

const PLAY_STEP_MS = 600

/** Corridor heatmap data plus slider / playback state. */
export function useHeatmap() {
  const [heatmap, setHeatmap] = useState<Heatmap | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [hour, setHour] = useState(0)
  const [metric, setMetric] = useState<HeatmapMetric>('risk')
  const [playing, setPlaying] = useState(false)
  const request = useRef<AbortController | null>(null)

  const load = useCallback(async (trip: TripRequest) => {
    // A newer trip cancels the heatmap request of the previous one.
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setHeatmap(null)
    setHour(0)
    setPlaying(false)
    setError(null)
    setLoading(true)
    try {
      setHeatmap(await fetchHeatmap(trip, controller.signal))
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Heatmap failed')
    } finally {
      if (request.current === controller) setLoading(false)
    }
  }, [])

  const lastHour = heatmap ? heatmap.hours.length - 1 : 0
  useEffect(() => {
    if (!playing || !lastHour) return
    const timer = setInterval(() => setHour((h) => (h >= lastHour ? 0 : h + 1)), PLAY_STEP_MS)
    return () => clearInterval(timer)
  }, [playing, lastHour])

  useEffect(() => () => request.current?.abort(), [])

  return { heatmap, loading, error, hour, setHour, metric, setMetric, playing, setPlaying, load }
}
