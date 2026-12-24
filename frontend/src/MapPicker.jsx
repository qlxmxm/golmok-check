import { useEffect } from 'react'
import { Circle, CircleMarker, MapContainer, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet'

const SEOUL = [37.5665, 126.978]
const RINGS = [[1000, '1km', '#d99100'], [300, '300m', '#2a78d6']]

function Events({ onPick, center }) {
  const map = useMap()
  useMapEvents({ click: (e) => onPick({ lat: e.latlng.lat, lon: e.latlng.wrap().lng }) })
  useEffect(() => {
    if (center) map.setView([center.lat, center.lon], 14) // 1km 원이 다 보이는 배율
  }, [center, map])
  return null
}

export default function MapPicker({ point, center, onPick }) {
  const shown = point ?? center
  return (
    <MapContainer center={SEOUL} zoom={11} className="map">
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Events onPick={onPick} center={center} />
      {shown && (
        <>
          {RINGS.map(([radius, name, color]) => (
            <Circle key={name} center={[shown.lat, shown.lon]} radius={radius} interactive={false}
              pathOptions={{ color, weight: 2, fillOpacity: 0.06 }} />
          ))}
          {RINGS.map(([radius, name]) => (
            // 원의 위쪽 끝에 거리 표시 (위도 1도 ≈ 111,320m)
            <CircleMarker key={name} center={[shown.lat + radius / 111320, shown.lon]} radius={0} interactive={false}>
              <Tooltip permanent direction="center" className="map-label">{name}</Tooltip>
            </CircleMarker>
          ))}
          <CircleMarker center={[shown.lat, shown.lon]} radius={7} pathOptions={{ fillOpacity: 1 }} />
        </>
      )}
    </MapContainer>
  )
}
