// Mapa de capas (controles base y manejo táctil tomados de Alertas Esmeraldas).
import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo, useRef, useState } from 'react'
import { CircleMarker, GeoJSON, ImageOverlay, LayersControl, MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import { Lock, Move } from 'lucide-react'
import L from 'leaflet'
import { LAYER_STYLE, MAP_CENTER, SATELLITE_URL, TILE_ATTRIBUTION, TILE_URL } from '../lib/tiles'

// En pantallas táctiles el mapa no captura el dedo: la página se desplaza aunque pase sobre el mapa.
const coarse = typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches

function BaseLayers() {
  return <LayersControl position="topright">
    <LayersControl.BaseLayer checked name="Plano"><TileLayer url={TILE_URL} attribution={TILE_ATTRIBUTION} maxZoom={19} /></LayersControl.BaseLayer>
    <LayersControl.BaseLayer name="Satélite"><TileLayer url={SATELLITE_URL} attribution="Imágenes &copy; Esri, Maxar, Earthstar Geographics" maxZoom={19} /></LayersControl.BaseLayer>
  </LayersControl>
}

function TouchPan() {
  const map = useMap()
  const [on, setOn] = useState(false)
  const ref = useRef(null)
  useEffect(() => { if (coarse) (on ? map.dragging.enable() : map.dragging.disable()) }, [on, map])
  useEffect(() => { if (ref.current) { L.DomEvent.disableClickPropagation(ref.current); L.DomEvent.disableScrollPropagation(ref.current) } }, [])
  if (!coarse) return null
  return <button ref={ref} type="button" aria-pressed={on} onClick={() => setOn((v) => !v)}
    className={`absolute bottom-3 left-3 z-[1000] inline-flex items-center gap-1.5 rounded-xl border-[1.5px] px-3 text-[14px] font-bold shadow-lift ${on ? 'border-plano bg-plano text-white' : 'border-line bg-white text-plano'}`} style={{ minHeight: 40 }}>
    {on ? <><Lock size={16} aria-hidden="true" />Fijar mapa</> : <><Move size={16} aria-hidden="true" />Mover mapa</>}
  </button>
}

// [oeste, sur, este, norte] → esquinas que usa Leaflet.
const corners = ([w, s, e, n]) => [[s, w], [n, e]]

// Encuadra las capas visibles cada vez que cambia el conjunto. Si hay un mapa (imagen), manda su extensión:
// una capa que sale de la ciudad (el río) no debe alejar la vista.
function Fit({ layers }) {
  const map = useMap()
  const signature = layers.map((l) => l.id).join('|')
  useEffect(() => {
    const bounds = L.latLngBounds([])
    const images = layers.filter((l) => l.image)
    ;(images.length ? images : layers).forEach((layer) => { const b = layer.image ? L.latLngBounds(corners(layer.bounds)) : L.geoJSON(layer.data).getBounds(); if (b.isValid()) bounds.extend(b) })
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [24, 24], maxZoom: 16, animate: false })
  }, [signature, map]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

// Acerca el mapa a un punto concreto (la ubicación de la persona).
function Follow({ point }) {
  const map = useMap()
  useEffect(() => { if (point) map.setView([point.latitude, point.longitude], Math.max(map.getZoom(), 16), { animate: false }) }, [point?.latitude, point?.longitude, map]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

function popup(feature, layer, title) {
  const box = document.createElement('div')
  const heading = document.createElement('strong')
  heading.textContent = title
  box.append(heading)
  // textContent evita interpretar como HTML los atributos del archivo.
  Object.entries(feature.properties || {}).filter(([key, value]) => key !== 'index' && value != null).slice(0, 8).forEach(([key, value]) => {
    const row = document.createElement('div')
    row.textContent = `${key}: ${String(value).slice(0, 120)}`
    box.append(row)
  })
  layer.bindPopup(box)
}

function Pick({ onPick }) {
  useMapEvents({ click: (event) => onPick({ latitude: event.latlng.lat, longitude: event.latlng.lng }) })
  return null
}

// Las capas muy densas (p. ej. la red vial) se dibujan en un lienzo para que el mapa siga fluido.
const DENSE = 1500

/**
 * layers: [{ id, name, category, data (GeoJSON), isTest }] o [{ id, image (URL), bounds, opacity }]
 * onPick: si se indica, un toque en el mapa entrega ese punto y las geometrías no abren ventanas.
 * point: punto consultado que se marca en el mapa.
 */
export default function LayerMap({ layers = [], className = 'map', label = 'Mapa de capas', onPick, point, follow }) {
  const canvas = useMemo(() => L.canvas({ padding: 0.5 }), [])
  return <div role="region" aria-label={label}>
    <MapContainer center={MAP_CENTER} zoom={13} className={className} scrollWheelZoom={false} dragging={!coarse} zoomSnap={0.25}>
      <TouchPan />
      <BaseLayers />
      {layers.map((l) => {
        if (l.image) return <ImageOverlay key={l.id} url={l.image} bounds={corners(l.bounds)} opacity={l.opacity} />
        const style = { ...(LAYER_STYLE[l.category] || LAYER_STYLE.perimeter), ...(l.isTest ? { dashArray: '8 6' } : {}) }
        const dense = l.data.features?.length > DENSE ? { renderer: canvas } : {}
        return <GeoJSON key={l.id} data={l.data} style={style} {...dense} interactive={!onPick}
          pointToLayer={(_feature, latlng) => L.circleMarker(latlng, { ...style, ...dense, radius: 7 })}
          onEachFeature={onPick ? undefined : (feature, layer) => popup(feature, layer, l.name)} />
      })}
      {onPick && <Pick onPick={onPick} />}
      {point && <CircleMarker center={[point.latitude, point.longitude]} radius={8} interactive={false} pathOptions={{ color: '#13302B', weight: 3, fillColor: '#ffffff', fillOpacity: 1 }} />}
      <Fit layers={layers} />
      <Follow point={follow} />
    </MapContainer>
  </div>
}

export const extentToGeoJson = (extent) => {
  const [w, s, e, n] = extent
  return { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]] } }
}
