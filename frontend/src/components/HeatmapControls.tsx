import type { Heatmap } from '../api'
import { formatEta } from '../api'
import type { HeatmapMetric } from '../constants'
import { HEATMAP_METRICS } from '../constants'

interface Props {
  heatmap: Heatmap | null
  loading: boolean
  error: string | null
  hour: number
  onHour: (hour: number) => void
  metric: HeatmapMetric
  onMetric: (metric: HeatmapMetric) => void
  playing: boolean
  onPlaying: (playing: boolean) => void
}

const METRIC_OPTIONS: HeatmapMetric[] = ['risk', 'wind', 'off']

export default function HeatmapControls({
  heatmap,
  loading,
  error,
  hour,
  onHour,
  metric,
  onMetric,
  playing,
  onPlaying,
}: Props) {
  const lastHour = heatmap ? heatmap.hours.length - 1 : 0
  const style = metric === 'off' ? null : HEATMAP_METRICS[metric]

  return (
    <div className="heatmap-controls">
      <div className="heatmap-row">
        <strong>Weather heatmap</strong>
        <div className="segmented" role="group" aria-label="Heatmap layer">
          {METRIC_OPTIONS.map((option) => (
            <button
              key={option}
              type="button"
              className={option === metric ? 'active' : undefined}
              onClick={() => onMetric(option)}
            >
              {option === 'off' ? 'Off' : HEATMAP_METRICS[option].label}
            </button>
          ))}
        </div>
      </div>

      {loading && <div className="heatmap-status">Loading corridor forecast...</div>}
      {error && <div className="heatmap-status error-text">{error}</div>}

      {heatmap && (
        <>
          <div className="heatmap-row">
            <button
              type="button"
              className="play"
              onClick={() => onPlaying(!playing)}
              aria-label={playing ? 'Pause' : 'Play'}
              disabled={metric === 'off'}
            >
              {playing ? '❚❚' : '▶'}
            </button>
            <input
              type="range"
              min={0}
              max={lastHour}
              value={hour}
              onChange={(e) => {
                onPlaying(false)
                onHour(Number(e.target.value))
              }}
              aria-label="Forecast hour after departure"
            />
            <span className="heatmap-time">
              +{hour} h &middot; {formatEta(heatmap.hours[hour])}
            </span>
          </div>
          {style && (
            <div className="heatmap-legend">
              {style.legend.map(([label, color]) => (
                <span key={label}>
                  <i style={{ background: color }} />
                  {label}
                </span>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}
