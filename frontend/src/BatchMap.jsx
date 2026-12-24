import { CircleMarker, MapContainer, TileLayer, Tooltip } from 'react-leaflet'
import { gradeInfo } from './Result.jsx'

/** 평가한 곳을 번호와 함께 지도에 찍는다. 색만으로 구분하지 않도록 번호와 결과를 적는다. */
export default function BatchMap({ rows }) {
  const located = rows.filter((r) => r.lat != null)
  const bounds = located.map((r) => [r.lat, r.lon])
  return (
    // key: 결과가 바뀌면 지도를 다시 만들어 범위를 맞춘다
    <MapContainer key={JSON.stringify(bounds)} className="map" bounds={bounds}
      boundsOptions={{ padding: [40, 40], maxZoom: 16 }} scrollWheelZoom={false}>
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
      />
      {located.map((r) => {
        const { tone, label } = gradeInfo(r)
        return (
          <CircleMarker key={r.no} center={[r.lat, r.lon]} radius={9}
            pathOptions={{ className: `dot ${tone}`, weight: 2, fillOpacity: 0.9 }}>
            <Tooltip permanent={located.length <= 10} direction="top">
              {r.no}. {r.name || r.industry} · {label}
            </Tooltip>
          </CircleMarker>
        )
      })}
    </MapContainer>
  )
}
