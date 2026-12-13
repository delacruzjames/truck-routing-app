import { useEffect } from 'react'
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { latLngBounds } from 'leaflet'
import type { RouteOptionsResponse } from '../api'
import { formatDuration } from '../api'
import { ROUTE_COLORS } from '../constants'

const US_CENTER: [number, number] = [39.5, -98.35]

function FitToRoutes({ plan }: { plan: RouteOptionsResponse }) {
  const map = useMap()
  useEffect(() => {
    const bounds = latLngBounds(plan.routes.flatMap((r) => r.geometry))
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40] })
  }, [map, plan])
  return null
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

  return (
    <MapContainer center={US_CENTER} zoom={4} className="map" preferCanvas>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {routes.map((route) => {
        const selected = route.id === selectedId
        return (
          <Polyline
            key={route.id}
            positions={route.geometry}
            pathOptions={{
              color: ROUTE_COLORS[route.id],
              weight: selected ? 7 : 4,
              opacity: selected ? 0.95 : 0.5,
            }}
            eventHandlers={{ click: () => onSelect(route.id) }}
          >
            <Tooltip sticky>
              Route {route.id}: {route.distance_miles} mi, {formatDuration(route.duration_s)}
            </Tooltip>
          </Polyline>
        )
      })}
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
