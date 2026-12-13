import { useState } from 'react'
import type { FormEvent } from 'react'
import 'leaflet/dist/leaflet.css'
import './App.css'
import { INTERVAL_OPTIONS, fetchTripPlan, formatDuration, formatEta, toDateTimeLocal } from './api'
import type { Checkpoint, IntervalMiles, TripPlan } from './api'
import RouteDetails from './components/RouteDetails'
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
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focusedCheckpoint, setFocusedCheckpoint] = useState<Checkpoint | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const selectedRoute = plan?.routes.find((r) => r.id === selectedId) ?? null

  function selectRoute(id: string) {
    setSelectedId(id)
    setFocusedCheckpoint(null)
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const result = await fetchTripPlan({
        origin,
        destination,
        departureTime: new Date(departure),
        intervalMiles,
        loadLb: Number(loadLb),
      })
      setPlan(result)
      setSelectedId(result.recommendation.route_id)
      setFocusedCheckpoint(null)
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
          <div className={`recommendation${plan.recommendation.warning ? ' has-warning' : ''}`}>
            <strong>Recommended: Route {plan.recommendation.route_id}</strong>
            <p>{plan.recommendation.reason}</p>
            {plan.recommendation.warning && <p className="warning">{plan.recommendation.warning}</p>}
          </div>
        )}

        {plan && (
          <ul className="route-list">
            {[...plan.routes].sort((a, b) => a.rank - b.rank).map((route) => {
              const arrival = route.checkpoints[route.checkpoints.length - 1]
              const { summary } = route
              return (
                <li key={route.id}>
                  <button
                    type="button"
                    className={`route-card${route.id === selectedId ? ' selected' : ''}`}
                    style={{ borderLeftColor: ROUTE_COLORS[route.id] }}
                    onClick={() => selectRoute(route.id)}
                  >
                    <strong>
                      Route {route.id}
                      {route.recommended && <span className="recommended-badge">Recommended</span>}
                      <span className="risk-badge" style={{ background: RISK_COLORS[summary.worst_level] }}>
                        Worst: {summary.worst_level}
                      </span>
                    </strong>
                    <span>
                      {route.distance_miles} mi &middot; {formatDuration(route.duration_s)} &middot; Arrive{' '}
                      {arrival ? formatEta(arrival.eta) : '-'}
                    </span>
                    <span className="risk-stats">
                      Severe {summary.severe_miles} mi &middot; High {summary.high_miles} mi &middot; Avg risk{' '}
                      {summary.average_risk.toFixed(2)}
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        )}

        {selectedRoute && (
          <RouteDetails
            route={selectedRoute}
            focusedIndex={focusedCheckpoint?.index ?? null}
            onFocus={setFocusedCheckpoint}
          />
        )}

        <div className="legend">
          <span>Risk level (route line and checkpoints)</span>
          {RISK_LEVELS.map((level) => (
            <span key={level} className="legend-item">
              <i style={{ background: RISK_COLORS[level] }} />
              {level}
            </span>
          ))}
        </div>
      </aside>
      <RouteMap plan={plan} selectedId={selectedId} onSelect={selectRoute} focusedCheckpoint={focusedCheckpoint} />
    </div>
  )
}

export default App
