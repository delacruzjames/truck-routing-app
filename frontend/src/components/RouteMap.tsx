import { useEffect, useRef } from 'react'
import { CircleMarker, MapContainer, Pane, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { latLngBounds } from 'leaflet'
import type { CircleMarker as LeafletCircleMarker } from 'leaflet'
import type { Checkpoint, Heatmap, LatLon, RouteOption, TripPlan } from '../api'
import { formatDuration, formatEta } from '../api'
import type { HeatmapMetric } from '../constants'
import { RISK_COLORS, ROUTE_COLORS } from '../constants'
import HeatmapLayer from './HeatmapLayer'

const US_CENTER: [number, number] = [39.5, -98.35]
const FOCUS_ZOOM = 10
const CHECKPOINT_PANE = 'checkpoints'

function FitToRoutes({ plan }: { plan: TripPlan }) {
  const map = useMap()
  useEffect(() => {
    const bounds = latLngBounds(plan.routes.flatMap((r) => r.geometry))
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40] })
  }, [map, plan])
  return null
}

function FlyToCheckpoint({ checkpoint }: { checkpoint: Checkpoint | null }) {
  const map = useMap()
  useEffect(() => {
    if (checkpoint) map.flyTo([checkpoint.lat, checkpoint.lon], Math.max(map.getZoom(), FOCUS_ZOOM))
  }, [map, checkpoint])
  return null
}

function CheckpointDetails({ checkpoint }: { checkpoint: Checkpoint }) {
  const { mile, eta, elapsed_s, weather, risk } = checkpoint
  return (
    <div className="checkpoint-popup">
      <strong>
        Mile {mile} &middot; <span style={{ color: RISK_COLORS[risk.level] }}>{risk.level}</span>
      </strong>
      <div>
        ETA {formatEta(eta)} (+{formatDuration(elapsed_s)})
      </div>
      <table>
        <tbody>
          <tr>
            <td>Wind</td>
            <td>
              {weather.wind_mph} mph (gusts {weather.gust_mph})
            </td>
            <td style={{ color: RISK_COLORS[risk.wind] }}>{risk.wind}</td>
          </tr>
          <tr>
            <td>Rain</td>
            <td>{weather.rain_in_hr} in/hr</td>
            <td style={{ color: RISK_COLORS[risk.rain] }}>{risk.rain}</td>
          </tr>
          <tr>
            <td>Snow</td>
            <td>{weather.snow_in_hr} in/hr</td>
            <td style={{ color: RISK_COLORS[risk.snow] }}>{risk.snow}</td>
          </tr>
        </tbody>
      </table>
      {risk.reasons.map((reason) => (
        <div key={reason} className="reason">
          {reason}
        </div>
      ))}
      <div className="forecast-hour">Forecast for {formatEta(weather.time)}</div>
    </div>
  )
}

function CheckpointMarker({ checkpoint, focused }: { checkpoint: Checkpoint; focused: boolean }) {
  const ref = useRef<LeafletCircleMarker>(null)
  useEffect(() => {
    if (focused) ref.current?.openPopup()
  }, [focused])

  return (
    <CircleMarker
      ref={ref}
      pane={CHECKPOINT_PANE}
      center={[checkpoint.lat, checkpoint.lon]}
      radius={checkpoint.risk.score >= 2 ? 8 : 6}
      pathOptions={{ color: '#fff', weight: 2, fillColor: RISK_COLORS[checkpoint.risk.level], fillOpacity: 1 }}
    >
      <Tooltip>
        Mile {checkpoint.mile} &middot; {checkpoint.risk.level} &middot; {formatEta(checkpoint.eta)}
      </Tooltip>
      <Popup>
        <CheckpointDetails checkpoint={checkpoint} />
      </Popup>
    </CircleMarker>
  )
}

function SelectedRouteLine({ route }: { route: RouteOption }) {
  return (
    <>
      {/* Casing in the route's own color keeps it identifiable under the risk colors. */}
      <Polyline positions={route.geometry} pathOptions={{ color: ROUTE_COLORS[route.id], weight: 11, opacity: 0.9 }} />
      {route.risk_segments.map((segment, i) => (
        <Polyline
          key={i}
          positions={segment.geometry}
          pathOptions={{ color: RISK_COLORS[segment.level], weight: 6, opacity: 1 }}
        >
          <Tooltip sticky>
            Route {route.id} &middot; {segment.level} risk
          </Tooltip>
        </Polyline>
      ))}
    </>
  )
}

interface Props {
  plan: TripPlan | null
  selectedId: string | null
  onSelect: (id: string) => void
  focusedCheckpoint: Checkpoint | null
  heatmap: Heatmap | null
  heatmapHour: number
  heatmapMetric: HeatmapMetric
  truck: LatLon | null
}

export default function RouteMap({
  plan,
  selectedId,
  onSelect,
  focusedCheckpoint,
  heatmap,
  heatmapHour,
  heatmapMetric,
  truck,
}: Props) {
  const others = plan?.routes.filter((r) => r.id !== selectedId) ?? []
  const selected = plan?.routes.find((r) => r.id === selectedId)

  return (
    <MapContainer center={US_CENTER} zoom={4} className="map" preferCanvas>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {heatmap && heatmapMetric !== 'off' && (
        <HeatmapLayer heatmap={heatmap} hour={heatmapHour} metric={heatmapMetric} />
      )}
      {others.map((route) => (
        <Polyline
          key={route.id}
          positions={route.geometry}
          pathOptions={{ color: ROUTE_COLORS[route.id], weight: 5, opacity: 0.45, dashArray: '8 6' }}
          eventHandlers={{ click: () => onSelect(route.id) }}
        >
          <Tooltip sticky>
            Route {route.id}: {route.distance_miles} mi, {formatDuration(route.duration_s)}. Click to select.
          </Tooltip>
        </Polyline>
      ))}
      {selected && <SelectedRouteLine key={selected.id} route={selected} />}
      {/* Own pane (and canvas) so markers always draw above route lines, whatever order layers mount in. */}
      <Pane name={CHECKPOINT_PANE} style={{ zIndex: 450 }}>
        {selected?.checkpoints.map((checkpoint) => (
          <CheckpointMarker
            key={`${selected.id}-${checkpoint.index}`}
            checkpoint={checkpoint}
            focused={checkpoint === focusedCheckpoint}
          />
        ))}
        {truck && heatmap && (
          <CircleMarker
            center={truck}
            radius={9}
            pathOptions={{ color: '#fff', weight: 3, fillColor: '#111827', fillOpacity: 1 }}
          >
            <Tooltip permanent direction="top" offset={[0, -10]}>
              Truck at +{heatmapHour} h
            </Tooltip>
          </CircleMarker>
        )}
      </Pane>
      {plan && (
        <>
          <CircleMarker pane={CHECKPOINT_PANE} center={[plan.origin.lat, plan.origin.lon]} radius={8} pathOptions={{ color: '#16a34a', fillOpacity: 1 }}>
            <Tooltip>Origin: {plan.origin.name}</Tooltip>
          </CircleMarker>
          <CircleMarker pane={CHECKPOINT_PANE} center={[plan.destination.lat, plan.destination.lon]} radius={8} pathOptions={{ color: '#dc2626', fillOpacity: 1 }}>
            <Tooltip>Destination: {plan.destination.name}</Tooltip>
          </CircleMarker>
          <FitToRoutes plan={plan} />
        </>
      )}
      <FlyToCheckpoint checkpoint={focusedCheckpoint} />
    </MapContainer>
  )
}
