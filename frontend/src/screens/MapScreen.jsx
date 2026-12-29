import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router'
import { getNearbyAddress } from '../api.js'
import Heatmap from '../Heatmap.jsx'
import { useEvaluation } from '../hooks.js'
import IndustrySelect from '../IndustrySelect.jsx'
import MapPicker from '../MapPicker.jsx'
import { toPath } from '../request.js'
import { gradeInfo } from '../Result.jsx'
import { Header } from '../ui.jsx'

export default function MapScreen({ industries }) {
  const [mode, setMode] = useState('pick')
  const navigate = useNavigate()
  return (
    <>
      <Header title="지도" />
      <div className="screen">
        <div className="segment" role="group" aria-label="지도 종류">
          <button type="button" aria-pressed={mode === 'pick'} onClick={() => setMode('pick')}>위치 고르기</button>
          <button type="button" aria-pressed={mode === 'heat'} onClick={() => setMode('heat')}>등급 지도</button>
        </div>
        {mode === 'heat'
          ? <Heatmap industries={industries} onPick={(industry, place) => navigate(toPath({ industry, ...place }))} />
          : <Picker industries={industries} />}
      </div>
    </>
  )
}

function Picker({ industries }) {
  const [industry, setIndustry] = useState('커피-음료')
  const [point, setPoint] = useState(null)
  const request = point && { industry, ...point }
  const result = useEvaluation(request)
  // 누른 곳의 근처 지번주소. 확인용이며 평가는 누른 좌표로 한다
  const near = useQuery({ queryKey: ['address', point], queryFn: () => getNearbyAddress(point), enabled: !!point })
  const data = result.data
  const grade = data && gradeInfo(data)
  return (
    <>
      <IndustrySelect list={industries} value={industry} onChange={setIndustry} />
      <div className="map-wrap">
        <MapPicker point={point} center={data?.location} onPick={setPoint} />
      </div>
      <div className="sheet" aria-live="polite">
        {!point && <p className="muted center">지도를 누르면 그 위치를 평가해요.</p>}
        {point && result.isPending && <p className="muted center">확인하는 중…</p>}
        {point && result.isError && <p className="note">{result.error.message}</p>}
        {point && data && (
          <>
            <div className="card-title">
              <span><b>{near.data?.address ?? data.location?.gu ?? '고른 위치'}</b><small>{industry}</small></span>
              <em className={`tag ${grade.tone}`}>{grade.label}</em>
            </div>
            {data.nearby && (
              <dl className="tiles">
                <div><dt>영업 중</dt><dd>{data.nearby.open}</dd></div>
                <div><dt>최근 1년 개업</dt><dd>{data.nearby.opened_1y}</dd></div>
                <div><dt>최근 1년 폐업</dt><dd>{data.nearby.closed_1y}</dd></div>
              </dl>
            )}
            <Link className="primary" to={toPath(request)}>자세히 보기</Link>
          </>
        )}
      </div>
    </>
  )
}
