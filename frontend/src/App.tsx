import { useState } from 'react'
import type { FormEvent } from 'react'
import 'leaflet/dist/leaflet.css'
import './App.css'
import { fetchRouteOptions, formatDuration } from './api'
import type { RouteOptionsResponse } from './api'
import RouteMap from './components/RouteMap'
import { ROUTE_COLORS } from './constants'

function App() {
  const [origin, setOrigin] = useState('Denver, CO')
  const [destination, setDestination] = useState('Salt Lake City, UT')
  const [plan, setPlan] = useState<RouteOptionsResponse | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const result = await fetchRouteOptions(origin, destination)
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
          <button type="submit" disabled={loading}>
            {loading ? 'Finding routes...' : 'Find routes'}
          </button>
        </form>

        {error && <p className="error">{error}</p>}

        {plan && (
          <ul className="route-list">
            {plan.routes.map((route) => (
              <li key={route.id}>
                <button
                  type="button"
                  className={`route-card${route.id === selectedId ? ' selected' : ''}`}
                  style={{ borderLeftColor: ROUTE_COLORS[route.id] }}
                  onClick={() => setSelectedId(route.id)}
                >
                  <strong>Route {route.id}</strong>
                  <span>
                    {route.distance_miles} mi &middot; {formatDuration(route.duration_s)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>
      <RouteMap plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
    </div>
  )
}

export default App
