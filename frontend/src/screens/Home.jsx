import { lazy, Suspense, useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router'
import { getNearbyAddress } from '../api.js'
import Evaluation from '../Evaluation.jsx'
import { useEvaluation } from '../hooks.js'
import IndustrySelect from '../IndustrySelect.jsx'
import { fromSearch, placeText, recentPlaces, toPath } from '../request.js'
import { Header } from '../ui.jsx'

// 지도 라이브러리는 따로 받는다
const MapPicker = lazy(() => import('../MapPicker.jsx'))
const QUICK = ['커피-음료', '한식음식점', '미용실', '치킨전문점']

export default function Home({ industries, account }) {
  // 평가 조건은 주소(URL)에 있다. 새로고침과 뒤로 가기가 그대로 동작한다
  const [params, setParams] = useSearchParams()
  const request = fromSearch(params)
  const summary = params.get('view') === 'summary'
  const point = request?.lat ? { lat: request.lat, lon: request.lon } : null
  const result = useEvaluation(request)
  const near = useQuery({ queryKey: ['address', point], queryFn: () => getNearbyAddress(point), enabled: !!point })

  const [industry, setIndustry] = useState(request?.industry ?? '커피-음료')
  const [address, setAddress] = useState(request?.address ?? '')
  const [more, setMore] = useState(false)
  const [locating, setLocating] = useState(false)
  const [problem, setProblem] = useState('')
  const chips = QUICK.includes(industry) ? QUICK : [industry, ...QUICK]
  useEffect(() => {
    if (request) setIndustry(request.industry)
    setAddress(request?.address ?? '')
  }, [params])

  const show = (next, view) => setParams(view ? { ...next, view } : next)
  const pickIndustry = (name) => {
    setIndustry(name)
    setMore(false)
    if (request) show({ ...request, industry: name }, summary && 'summary') // 보고 있던 곳을 새 업종으로 다시 계산
  }
  const useHere = () => {
    setLocating(true)
    setProblem('')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => { setLocating(false); show({ industry, lat: coords.latitude.toFixed(6), lon: coords.longitude.toFixed(6) }) },
      () => { setLocating(false); setProblem('현재 위치를 가져오지 못했어요. 위치 권한을 확인해 주세요.') },
      { timeout: 10000 },
    )
  }

  return (
    <>
      <Header title="골목체크" />
      <div className="screen">
        <form className="screen inner" onSubmit={(e) => { e.preventDefault(); show({ industry, address: address.trim() }) }}>
          {!request && <h2 className="ask">어디에서<br />가게를 열어 볼까요?</h2>}
          <label className="field">
            <span>주소 (지번 또는 도로명)</span>
            <input value={address} placeholder={(point && near.data?.address) || '예: 성동구 성수동2가 302-4'}
              onChange={(e) => setAddress(e.target.value)} />
          </label>
          <div className="chips" role="group" aria-label="업종">
            {chips.map((name) => (
              <button key={name} type="button" className="chip" aria-pressed={industry === name}
                onClick={() => pickIndustry(name)}>{name}</button>
            ))}
            <button type="button" className="chip" aria-expanded={more} onClick={() => setMore(!more)}>더보기</button>
          </div>
          {more && <IndustrySelect list={industries} value={industry} onChange={pickIndustry} />}
          <div className="map-wrap">
            <Suspense fallback={<div className="card skeleton" style={{ height: 260 }} />}>
              <MapPicker point={point} center={result.data?.location}
                onPick={({ lat, lon }) => show({ industry, lat: lat.toFixed(6), lon: lon.toFixed(6) }, 'summary')} />
            </Suspense>
          </div>
          {window.isSecureContext && 'geolocation' in navigator && (
            <div className="shortcuts">
              <button type="button" className="chip" disabled={locating} onClick={useHere}>
                {locating ? '위치 확인 중…' : '◎ 현재 위치로 평가'}
              </button>
            </div>
          )}
          {problem && <p className="note">{problem}</p>}
          <button className="primary" disabled={!address.trim()}>주소로 평가하기</button>
        </form>
        {request ? (
          <Evaluation request={request} industries={industries} account={account} summary={summary}
            onExpand={() => setParams(request, { replace: true })} />
        ) : <Recent />}
        {!request && <p className="muted center">주소를 쓰거나 지도를 누르면 비슷한 점포들의 폐업 이력을 보여 드려요.</p>}
      </div>
    </>
  )
}

function Recent() {
  const items = recentPlaces()
  if (!items.length) return null
  return (
    <section>
      <p className="section-label">최근에 본 곳</p>
      {items.map((r) => (
        <Link key={toPath(r.request)} className="row" to={toPath(r.request)}>
          <span><b>{r.request.industry}</b><small>{placeText(r.request, r.label)}</small></span>
          <em className={`tag ${r.grade.tone}`}>{r.grade.label}</em>
        </Link>
      ))}
    </section>
  )
}
