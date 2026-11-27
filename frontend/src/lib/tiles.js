// Mapas base (mismos proveedores que Alertas Esmeraldas).
export const MAP_CENTER = [0.9682, -79.6517]
export const TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
export const TILE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
export const SATELLITE_URL = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'

export const LAYER_STYLE = {
  perimeter: { color: '#0B5D52', weight: 3, fillColor: '#0B5D52', fillOpacity: 0.08 },
  flood_inventory: { color: '#9E1F14', weight: 2, fillColor: '#D93A2B', fillOpacity: 0.45 },
  waterways: { color: '#14476E', weight: 3, fillColor: '#BFDDF2', fillOpacity: 0.5 },
  road_network: { color: '#4A4A4A', weight: 1.75, fillOpacity: 0 },
  outline: { color: '#13302B', weight: 1.5, fillOpacity: 0 },
  footprint: { color: '#6B4E00', weight: 2, dashArray: '6 6', fillColor: '#F8E7A1', fillOpacity: 0.15 }
}
