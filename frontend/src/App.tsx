import { useState } from 'react'
import type { FormEvent } from 'react'
import 'leaflet/dist/leaflet.css'
import './App.css'
import { INTERVAL_OPTIONS, fetchRouteOptions, formatDuration, formatEta, toDateTimeLocal } from './api'
import type { IntervalMiles, RouteOptionsResponse } from './api'
import RouteMap from './components/RouteMap'
import { RISK_COLORS, RISK_LEVELS, ROUTE_COLORS } from './constants'

function nextQuarterHour(): Date {
  const date = new Date()
  date.setMinutes(Math.ceil(date.getMinutes() / 15) * 15, 0, 0)
  return date
}

function App() {
  const [origin, setOrigin] = useState('Denver, CO')
  const [destination, setDestination] = useState('Salt Lake City, UT')
  const [departure, setDeparture] = useState(() => toDateTimeLocal(nextQuarterHour()))
  const [intervalMiles, setIntervalMiles] = useState<IntervalMiles>(25)
  const [loadLb, setLoadLb] = useState('42000')
  const [plan, setPlan] = useState<RouteOptionsResponse | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const result = await fetchRouteOptions({
        origin,
        destination,
        departureTime: new Date(departure),
        intervalMiles,
        loadLb: Number(loadLb),
      })
      setPlan(result)
      setSelectedId(result.routes[0]?.id ?? null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <h1>Weather-Aware Truck Routing</h1>
        <form onSubmit={handleSubmit} className="trip-form">
          <label>
            Origin
            <input value={origin} onChange={(e) => setOrigin(e.target.value)} required />
          </label>
          <label>
            Destination
            <input value={destination} onChange={(e) => setDestination(e.target.value)} required />
          </label>
          <label>
            Departure
            <input
              type="datetime-local"
              value={departure}
              onChange={(e) => setDeparture(e.target.value)}
              required
            />
          </label>
          <label>
            Load weight (lb)
            <input
              type="number"
              min={0}
              max={200000}
              step={500}
              value={loadLb}
              onChange={(e) => setLoadLb(e.target.value)}
              required
            />
          </label>
          <label>
            Weather checkpoint every
            <select
              value={intervalMiles}
              onChange={(e) => setIntervalMiles(Number(e.target.value) as IntervalMiles)}
            >
              {INTERVAL_OPTIONS.map((miles) => (
                <option key={miles} value={miles}>
                  {miles} miles
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={loading}>
            {loading ? 'Finding routes...' : 'Find routes'}
          </button>
        </form>

        {error && <p className="error">{error}</p>}

        {plan && (
          <ul className="route-list">
            {plan.routes.map((route) => {
              const arrival = route.checkpoints[route.checkpoints.length - 1]
              const worst = route.checkpoints.reduce(
                (max, c) => (c.risk.score > max.score ? c.risk : max),
                route.checkpoints[0].risk,
              )
              return (
                <li key={route.id}>
                  <button
                    type="button"
                    className={`route-card${route.id === selectedId ? ' selected' : ''}`}
                    style={{ borderLeftColor: ROUTE_COLORS[route.id] }}
                    onClick={() => setSelectedId(route.id)}
                  >
                    <strong>
                      Route {route.id}
                      <span className="risk-badge" style={{ background: RISK_COLORS[worst.level] }}>
                        Worst: {worst.level}
                      </span>
                    </strong>
                    <span>
                      {route.distance_miles} mi &middot; {formatDuration(route.duration_s)}
                    </span>
                    <span>
                      Arrive {arrival ? formatEta(arrival.eta) : '-'} &middot; {route.checkpoints.length} checkpoints
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        )}

        <div className="legend">
          <span>Checkpoint risk</span>
          {RISK_LEVELS.map((level) => (
            <span key={level} className="legend-item">
              <i style={{ background: RISK_COLORS[level] }} />
              {level}
            </span>
          ))}
        </div>
      </aside>
      <RouteMap plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
    </div>
  )
}

export default App
