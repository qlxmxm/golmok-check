import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import IndustrySelect from '../IndustrySelect.jsx'
import { placeText, recentPlaces, toPath } from '../request.js'
import { Header } from '../ui.jsx'

const QUICK = ['커피-음료', '한식음식점', '미용실', '치킨전문점']

export default function Home({ industries }) {
  const navigate = useNavigate()
  const [industry, setIndustry] = useState('커피-음료')
  const [address, setAddress] = useState('')
  const [more, setMore] = useState(false)
  const [locating, setLocating] = useState(false)
  const [problem, setProblem] = useState('')
  const chips = QUICK.includes(industry) ? QUICK : [industry, ...QUICK]

  const useHere = () => {
    setLocating(true)
    setProblem('')
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => navigate(toPath({ industry, lat: coords.latitude.toFixed(6), lon: coords.longitude.toFixed(6) })),
      () => { setLocating(false); setProblem('현재 위치를 가져오지 못했어요. 위치 권한을 확인해 주세요.') },
      { timeout: 10000 },
    )
  }

  return (
    <>
      <Header title="골목체크" />
      <form className="screen" onSubmit={(e) => { e.preventDefault(); navigate(toPath({ industry, address: address.trim() })) }}>
        <h2 className="ask">어디에서<br />가게를 열어 볼까요?</h2>
        <label className="field">
          <span>주소 (지번 또는 도로명)</span>
          <input value={address} placeholder="예: 성동구 성수동2가 302-4" onChange={(e) => setAddress(e.target.value)} />
        </label>
        <div className="shortcuts">
          {window.isSecureContext && 'geolocation' in navigator && (
            <button type="button" className="chip" disabled={locating} onClick={useHere}>
              {locating ? '위치 확인 중…' : '◎ 현재 위치로 평가'}
            </button>
          )}
          <Link className="chip" to="/map">지도에서 고르기</Link>
        </div>
        {problem && <p className="note">{problem}</p>}
        <p className="section-label">업종</p>
        <div className="chips" role="group" aria-label="업종">
          {chips.map((name) => (
            <button key={name} type="button" className="chip" aria-pressed={industry === name}
              onClick={() => { setIndustry(name); setMore(false) }}>{name}</button>
          ))}
          <button type="button" className="chip" aria-expanded={more} onClick={() => setMore(!more)}>더보기</button>
        </div>
        {more && (
          <IndustrySelect list={industries} value={industry} onChange={(name) => { setIndustry(name); setMore(false) }} />
        )}
        <button className="primary" disabled={!address.trim()}>평가하기</button>
        <Recent />
        <p className="muted center">서울에서 가게를 열기 전에 비슷한 점포들의 폐업 이력을 참고해 보세요.</p>
      </form>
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
