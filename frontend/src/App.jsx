import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { evaluate, getIndustries, getNearbyAddress } from './api.js'
import Batch from './Batch.jsx'
import Compare from './Compare.jsx'
import Heatmap from './Heatmap.jsx'
import IndustrySelect from './IndustrySelect.jsx'
import MapPicker from './MapPicker.jsx'
import Overview from './Overview.jsx'
import Result from './Result.jsx'

export default function App() {
  const industries = useQuery({ queryKey: ['industries'], queryFn: getIndustries, staleTime: Infinity })
  const result = useMutation({ mutationFn: evaluate })
  const [industry, setIndustry] = useState('커피-음료')
  const [address, setAddress] = useState('')
  const [point, setPoint] = useState(null)
  const [tab, setTab] = useState('single')
  // 지도에서 누른 곳의 근처 지번주소. 확인용이며 평가는 누른 좌표로 한다
  const near = useQuery({ queryKey: ['address', point], queryFn: () => getNearbyAddress(point), enabled: !!point })
  const found = point ? near.data : null

  // 입력이 바뀌면 이전 결과는 지운다 (다른 조건의 결과로 읽히지 않게)
  const change = (setter) => (value) => { setter(value); result.reset() }

  const submit = (e) => {
    e.preventDefault()
    result.mutate({
      industry,
      ...(point ?? { address: address.trim() }),
    })
  }

  // 지도의 칸이나 업종별 표에서 넘어오면 그 위치를 바로 평가한다. place 는 {lat, lon} 또는 {address}
  const openDetail = (name, place) => {
    setIndustry(name)
    setPoint(place.address ? null : place)
    setAddress(place.address ?? '')
    setTab('single')
    result.mutate({ industry: name, ...place })
  }

  return (
    <main>
      <header>
        <h1>골목체크</h1>
        <p className="muted">서울에서 가게를 열기 전에, 비슷한 점포들의 폐업 이력을 참고해 보세요.</p>
      </header>
      <nav className="tabs">
        {[['single', '한 곳 평가'], ['overview', '위치로 업종 보기'], ['batch', '파일로 여러 곳'], ['heat', '지도로 보기']].map(([key, label]) => (
          <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)}>{label}</button>
        ))}
      </nav>
      {/* 탭을 오가도 입력과 결과가 남도록 숨기기만 한다 */}
      <div hidden={tab !== 'batch'}>
        <Batch industries={industries.data ?? []} />
      </div>
      {tab === 'heat' && <Heatmap industries={industries.data ?? []} onPick={openDetail} />}
      <div hidden={tab !== 'overview'}>
        <Overview active={tab === 'overview'} onDetail={openDetail} />
      </div>
      {tab === 'single' && (
        <div className="layout">
          <form onSubmit={submit}>
            <label>
              업종
              <IndustrySelect list={industries.data ?? []} value={industry} onChange={change(setIndustry)} />
            </label>
            <label>
              주소 (지번 또는 도로명)
              <input
                value={point ? (found?.address ?? '') : address}
                placeholder="예: 성동구 성수동2가 302-4"
                onChange={(e) => { change(setAddress)(e.target.value); setPoint(null) }}
              />
            </label>
            <p className="muted">
              {!point ? '주소를 쓰거나 지도를 눌러 위치를 고르세요.'
                : found?.address ? `누른 곳의 근처 주소예요 (약 ${found.distance_m}m). 평가는 누른 위치로 해요.`
                : found ? '지도에서 고른 위치로 평가해요. 가까운 곳에 확인되는 주소가 없어요.'
                : '지도에서 고른 위치로 평가해요.'}
            </p>
            <button disabled={result.isPending || (!point && !address.trim())}>
              {result.isPending ? '확인하는 중…' : '평가하기'}
            </button>
            {industries.isError && <p className="note">서버에 연결하지 못했어요.</p>}
            {result.isError && <p className="note">{result.error.message}</p>}
          </form>
          <MapPicker
            point={point}
            center={result.data?.location}
            onPick={(p) => { change(setPoint)(p); setAddress('') }}
          />
          {result.data && <Result data={result.data} request={result.variables} />}
          {result.data && !['unidentified', 'mall'].includes(result.data.status) && (
            <Compare key={result.submittedAt} industries={industries.data ?? []}
              base={result.variables} data={result.data} />
          )}
        </div>
      )}
    </main>
  )
}
