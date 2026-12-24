import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { MapContainer, Popup, Rectangle, TileLayer } from 'react-leaflet'
import { getHeatmap } from './api.js'

// 지도는 캔버스에 그려서 CSS 변수를 못 쓴다. styles.css 의 상태 색과 같은 값.
const GRADES = [
  ['안정', '●', 'good', '#0aac23'],
  ['보통', '▲', 'warning', '#fbb315'],
  ['주의', '■', 'critical', '#dc3c3d'],
]

export default function Heatmap({ industries, onPick }) {
  const graded = industries.filter((i) => i.graded)
  const [industry, setIndustry] = useState('커피-음료')
  const [shown, setShown] = useState(['안정', '보통', '주의'])
  const [picked, setPicked] = useState(null)
  const heat = useQuery({ queryKey: ['heatmap', industry], queryFn: () => getHeatmap(industry), staleTime: Infinity })
  const data = heat.data
  const [dLat, dLon] = data?.step ?? [0, 0]

  const toggle = (grade) => {
    setShown((list) => (list.includes(grade) ? list.filter((g) => g !== grade) : [...list, grade]))
    setPicked(null)
  }

  return (
    <div className="card">
      <label className="pick">
        업종 (등급을 내는 업종)
        <select value={industry} onChange={(e) => { setIndustry(e.target.value); setPicked(null) }}>
          {graded.map((i) => <option key={i.name}>{i.name}</option>)}
        </select>
      </label>
      <fieldset className="filters">
        <legend>표시할 등급</legend>
        {GRADES.map(([grade, icon, tone]) => (
          <label key={grade}>
            <input type="checkbox" checked={shown.includes(grade)} onChange={() => toggle(grade)} />
            <span className={`mark ${tone}`} aria-hidden="true">{icon}</span> {grade}
            {data && <span className="muted"> {data.cells.filter((c) => c[2] === grade).length}칸</span>}
          </label>
        ))}
      </fieldset>
      <p className="muted">
        한 칸은 약 500m예요. 칸 가운데를 한 곳 평가와 같은 방식으로 계산했어요. 칠하지 않은 곳은 비슷한 점포가 적어
        데이터가 부족한 곳이에요. 칸을 누르면 등급을 볼 수 있어요.
      </p>
      {heat.isPending && <p className="muted">지도를 계산하는 중…</p>}
      {heat.isError && <p className="note">{heat.error.message}</p>}
      {data?.notes.map((n) => <p className="note" key={n}>{n}</p>)}
      {data && data.cells.length === 0 && <p className="note">표본이 충분한 칸이 없어 지도를 칠하지 못했어요.</p>}
      <MapContainer className="map heat" center={[37.5665, 126.978]} zoom={11} preferCanvas scrollWheelZoom={false}>
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        />
        {data?.cells.filter((c) => shown.includes(c[2])).map(([lat, lon, grade]) => (
          <Rectangle
            key={`${industry}:${lat}:${lon}`}
            bounds={[[lat - dLat / 2, lon - dLon / 2], [lat + dLat / 2, lon + dLon / 2]]}
            pathOptions={{ stroke: false, fillOpacity: 0.5, fillColor: GRADES.find((g) => g[0] === grade)[3] }}
            eventHandlers={{ click: () => setPicked({ lat, lon, grade }) }}
          />
        ))}
        {picked && (
          <Popup position={[picked.lat, picked.lon]} eventHandlers={{ remove: () => setPicked(null) }}>
            <b>{industry} · {picked.grade}</b>
            <br />
            <button type="button" className="link" onClick={() => onPick(industry, { lat: picked.lat, lon: picked.lon })}>
              이 위치의 이유 보기
            </button>
          </Popup>
        )}
      </MapContainer>
      {data && (
        <>
          <p className="disclaimer">{data.disclaimer}</p>
          <p className="muted">데이터 기준일 {data.data_as_of} · 출처: 서울 열린데이터광장 인허가 정보</p>
        </>
      )}
    </div>
  )
}
