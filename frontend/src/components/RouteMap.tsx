import { useEffect } from 'react'
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { latLngBounds } from 'leaflet'
import type { RouteOption, RouteOptionsResponse } from '../api'
import { formatDuration, formatEta } from '../api'
import { RISK_COLORS, ROUTE_COLORS } from '../constants'

const US_CENTER: [number, number] = [39.5, -98.35]

function FitToRoutes({ plan }: { plan: RouteOptionsResponse }) {
  const map = useMap()
  useEffect(() => {
    const bounds = latLngBounds(plan.routes.flatMap((r) => r.geometry))
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40] })
  }, [map, plan])
  return null
}

function CheckpointMarkers({ route }: { route: RouteOption }) {
  return (
    <>
      {route.checkpoints.map(({ index, lat, lon, mile, eta, elapsed_s, weather, risk }) => (
        <CircleMarker
          key={index}
          center={[lat, lon]}
          radius={risk.score >= 2 ? 8 : 6}
          pathOptions={{ color: '#fff', weight: 2, fillColor: RISK_COLORS[risk.level], fillOpacity: 1 }}
        >
          <Tooltip>
            <div className="checkpoint-tooltip">
              <strong>
                Mile {mile} &middot; <span style={{ color: RISK_COLORS[risk.level] }}>{risk.level}</span>
              </strong>
              <div>
                ETA {formatEta(eta)} (+{formatDuration(elapsed_s)})
              </div>
              <div>
                Wind {weather.wind_mph} mph (gusts {weather.gust_mph}) &middot; Rain {weather.rain_in_hr} in/hr &middot; Snow{' '}
                {weather.snow_in_hr} in/hr
              </div>
              {risk.reasons.map((reason) => (
                <div key={reason} className="reason">
                  {reason}
                </div>
              ))}
            </div>
          </Tooltip>
        </CircleMarker>
      ))}
    </>
  )
}

interface Props {
  plan: RouteOptionsResponse | null
  selectedId: string | null
  onSelect: (id: string) => void
}

export default function RouteMap({ plan, selectedId, onSelect }: Props) {
  // Draw the selected route last so it sits on top of the others.
  const routes = plan
    ? [...plan.routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId))
    : []
  const selected = plan?.routes.find((r) => r.id === selectedId)

  return (
    <MapContainer center={US_CENTER} zoom={4} className="map" preferCanvas>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {routes.map((route) => {
        const isSelected = route.id === selectedId
        return (
          <Polyline
            key={route.id}
            positions={route.geometry}
            pathOptions={{
              color: ROUTE_COLORS[route.id],
              weight: isSelected ? 7 : 4,
              opacity: isSelected ? 0.95 : 0.5,
            }}
            eventHandlers={{ click: () => onSelect(route.id) }}
          >
            <Tooltip sticky>
              Route {route.id}: {route.distance_miles} mi, {formatDuration(route.duration_s)}
            </Tooltip>
          </Polyline>
        )
      })}
      {selected && <CheckpointMarkers route={selected} />}
      {plan && (
        <>
          <CircleMarker center={[plan.origin.lat, plan.origin.lon]} radius={8} pathOptions={{ color: '#16a34a', fillOpacity: 1 }}>
            <Tooltip>Origin: {plan.origin.name}</Tooltip>
          </CircleMarker>
          <CircleMarker center={[plan.destination.lat, plan.destination.lon]} radius={8} pathOptions={{ color: '#dc2626', fillOpacity: 1 }}>
            <Tooltip>Destination: {plan.destination.name}</Tooltip>
          </CircleMarker>
          <FitToRoutes plan={plan} />
        </>
      )}
    </MapContainer>
  )
}
