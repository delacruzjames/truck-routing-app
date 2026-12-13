import type { Checkpoint, RouteOption } from '../api'
import { formatEta } from '../api'
import { RISK_COLORS, RISK_LEVELS } from '../constants'

interface Props {
  route: RouteOption
  focusedIndex: number | null
  onFocus: (checkpoint: Checkpoint) => void
}

export default function RouteDetails({ route, focusedIndex, onFocus }: Props) {
  const { summary } = route
  const levels = RISK_LEVELS.filter((level) => summary.miles_by_level[level] > 0)

  return (
    <section className="route-details">
      <h2>Route {route.id} risk by distance</h2>
      <div className="risk-bar" role="img" aria-label="Miles at each risk level">
        {levels.map((level) => (
          <span
            key={level}
            style={{ flexGrow: summary.miles_by_level[level], background: RISK_COLORS[level] }}
            title={`${level}: ${summary.miles_by_level[level]} mi`}
          />
        ))}
      </div>
      <ul className="risk-bar-legend">
        {levels.map((level) => (
          <li key={level}>
            <i style={{ background: RISK_COLORS[level] }} />
            {level} {summary.miles_by_level[level]} mi
          </li>
        ))}
      </ul>

      <h2>Checkpoints</h2>
      <ol className="checkpoint-list">
        {route.checkpoints.map((checkpoint) => (
          <li key={checkpoint.index}>
            <button
              type="button"
              className={checkpoint.index === focusedIndex ? 'focused' : undefined}
              onClick={() => onFocus(checkpoint)}
            >
              <i style={{ background: RISK_COLORS[checkpoint.risk.level] }} />
              <span className="mile">Mi {checkpoint.mile}</span>
              <span className="eta">{formatEta(checkpoint.eta)}</span>
              <span className="conditions">
                {checkpoint.weather.wind_mph} mph
                {checkpoint.weather.rain_in_hr > 0 && ` · ${checkpoint.weather.rain_in_hr}" rain`}
                {checkpoint.weather.snow_in_hr > 0 && ` · ${checkpoint.weather.snow_in_hr}" snow`}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  )
}
