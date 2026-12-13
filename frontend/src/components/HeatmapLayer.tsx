import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import type { Layer } from 'leaflet'
import { HeatLayer } from 'leaflet.heat'
import type { Heatmap } from '../api'
import type { HeatmapMetric } from '../constants'
import { HEATMAP_METRICS } from '../constants'

const METERS_PER_MILE = 1609.344
// Between tiles (200) and route lines (overlayPane, 400).
const HEATMAP_PANE = 'heatmap'

// leaflet.heat's types extend Leaflet 2's generic Layer; with Leaflet 1.9 types the
// inherited Layer methods are lost, so restore them here.
type HeatLayerInstance = HeatLayer & Layer
const MIN_RADIUS_PX = 10
const MAX_RADIUS_PX = 70

interface Props {
  heatmap: Heatmap
  hour: number
  metric: Exclude<HeatmapMetric, 'off'>
}

/**
 * One leaflet.heat layer for the lifetime of the map. Moving the slider only swaps
 * the point list (setLatLngs) instead of rebuilding the layer, which keeps playback smooth.
 */
export default function HeatmapLayer({ heatmap, hour, metric }: Props) {
  const map = useMap()
  const layerRef = useRef<HeatLayerInstance | null>(null)

  useEffect(() => {
    if (!map.getPane(HEATMAP_PANE)) map.createPane(HEATMAP_PANE).style.zIndex = '350'
    // maxZoom 0: intensities are absolute risk / wind values, not point densities, so they must
    // not fade when zoomed out (leaflet.heat divides by 2^(maxZoom - zoom)).
    const layer = new HeatLayer([], { pane: HEATMAP_PANE, max: 1, maxZoom: 0, minOpacity: 0.3 }) as HeatLayerInstance
    layer.addTo(map)
    layerRef.current = layer
    return () => {
      layer.remove()
      layerRef.current = null
    }
  }, [map])

  // Grid points are a fixed distance apart, so the blob size in pixels must follow the zoom.
  useEffect(() => {
    function resize() {
      const metersPerPixel = (40_075_016.686 * Math.cos((map.getCenter().lat * Math.PI) / 180)) / 2 ** (map.getZoom() + 8)
      const spacingPx = (heatmap.spacing_miles * METERS_PER_MILE) / metersPerPixel
      // Radius plus blur reaches about one spacing, so neighbours just meet. Much more overlap
      // would add up and make a Moderate area look High.
      const radius = Math.min(Math.max(spacingPx * 0.5, MIN_RADIUS_PX), MAX_RADIUS_PX)
      layerRef.current?.setOptions({ radius, blur: Math.max(spacingPx * 0.6, radius), gradient: HEATMAP_METRICS[metric].gradient })
    }
    resize()
    map.on('zoomend', resize)
    return () => {
      map.off('zoomend', resize)
    }
  }, [map, heatmap, metric])

  useEffect(() => {
    const values = metric === 'risk' ? heatmap.risk[hour] : heatmap.wind_mph[hour]
    if (!values) return
    const { intensity } = HEATMAP_METRICS[metric]
    const latlngs: Array<[number, number, number]> = []
    heatmap.points.forEach(([lat, lon], i) => {
      const value = intensity(values[i])
      if (value > 0) latlngs.push([lat, lon, value])
    })
    layerRef.current?.setLatLngs(latlngs)
  }, [heatmap, hour, metric])

  return null
}
