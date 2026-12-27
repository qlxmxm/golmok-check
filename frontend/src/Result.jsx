import { useQuery } from '@tanstack/react-query'
import { getAiGuide } from './api.js'
import { useEffect, useRef } from 'react'
import TradeArea from './TradeArea.jsx'

const GRADES = { 안정: ['●', 'good'], 보통: ['▲', 'warning'], 주의: ['■', 'critical'] }
const TITLES = {
  stats_only: '이 업종은 등급 없이 통계만 보여 드려요',
  insufficient: '데이터 부족',
  mall: '등급을 내지 않는 위치예요',
  unidentified: '미식별',
}

const SHORT = { stats_only: '등급 없음', insufficient: '데이터 부족', mall: '등급 제외 위치' }

/** 표와 지도에서 쓰는 짧은 결과 표시 */
export function gradeInfo(data) {
  if (data.status !== 'graded') return { icon: '○', tone: 'none', label: SHORT[data.status] }
  const [icon, tone] = GRADES[data.grade]
  return { icon, tone, label: data.grade }
}

export function Grade({ data }) {
  if (data.status !== 'graded') return <h2>{TITLES[data.status]}</h2>
  const [icon, tone] = GRADES[data.grade]
  return <p className={`grade ${tone}`}><span aria-hidden="true">{icon}</span> {data.grade}</p>
}

// AI 가 검색한 자료만 읽고 쓴 설명. 자료마다 출처를 붙인다
function AiAdvice({ items }) {
  return (
    <section>
      <h3>계약 전에 확인할 점 <span className="ai-tag">AI</span></h3>
      <p className="muted"><small>AI가 관련 자료를 찾아 정리했어요. 틀릴 수 있으니 출처를 확인하세요.</small></p>
      <ul className="checks">
        {items.map((c) => (
          <li key={c.title + c.text}>
            <div>{c.text}</div>
            <small>
              근거: {c.title} · {c.source?.url
                ? <a href={c.source.url} target="_blank" rel="noreferrer">{c.source.name}</a>
                : (c.source?.name ?? '일반 확인 항목')}
            </small>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Checkpoints({ items }) {
  return (
    <section>
      <h3>계약 전에 확인할 점</h3>
      <ul className="checks">
        {items.map((c) => (
          <li key={c.id}>
            <b>{c.title}</b>
            <div>{c.text}</div>
            <small>
              {!c.source ? '일반 확인 항목' : c.source.url
                ? <>출처: <a href={c.source.url} target="_blank" rel="noreferrer">{c.source.name}</a></>
                : `출처: ${c.source.name}`}
            </small>
          </li>
        ))}
      </ul>
    </section>
  )
}

// 가운데 선이 기준(과거 기록은 서울 업종 전체, 상권은 서울 상권 평균). 숫자(%)는 적지 않는다
function Diff({ reason }) {
  const { diff, full, label } = reason
  if (diff == null) return null
  const width = Math.max(Math.min(Math.abs(diff) / full, 1), 0.04) * 50
  return (
    <div className="axis" role="img" aria-label={label}>
      <span className={`bar ${diff > 0 ? 'higher' : 'lower'}`} style={{ width: `${width}%` }} />
    </div>
  )
}

// 붐비는 정도. 폐업과는 상관없어 회색으로 그린다
function Crowd({ reason }) {
  return (
    <div className="crowd" role="img" aria-label={reason.text}>
      <span>적음</span>
      <div className="crowd-track"><i style={{ width: `${Math.max(reason.fill * 100, 4)}%` }} /></div>
      <span>많음</span>
    </div>
  )
}

function Reasons({ reasons, lines }) {
  return (
    <section>
      <h3>이 위치의 기록</h3>
      <div className="legend">
        <span><i className="swatch lower" />서울 기준보다 폐업이 적음</span>
        <span><i className="swatch higher" />많음</span>
      </div>
      <ul className="reasons">
        {reasons.map((r, i) => (
          <li key={r.key}>
            <div><b>{r.title}</b></div>
            {r.key === 'open' ? <Crowd reason={r} /> : <Diff reason={r} />}
            <small>{lines?.[i] ?? r.text} <b className={`compare ${r.compare}`}>{r.label}</b></small>
          </li>
        ))}
      </ul>
      <ul className="muted how">
        <li>1km: 2015~2023년에 새로 연 가게가 3년 안에 닫은 기록</li>
        <li>상권: 지금 있는 가게들이 최근 1년에 닫은 기록</li>
        <li>300m: 서울의 다른 동네보다 같은 업종이 많은지 적은지. 많다고 폐업이 많다는 뜻은 아니에요.</li>
        <li>막대는 참고 기록이에요. 등급은 따로 계산해서 막대와 다를 수 있어요.</li>
      </ul>
    </section>
  )
}

export default function Result({ data, request }) {
  // 결과를 먼저 보여 주고, AI 설명은 도착하면 바꿔 넣는다. 실패하면 기본 문장 그대로
  const ai = useQuery({
    queryKey: ['guide', request],
    queryFn: () => getAiGuide(request),
    enabled: data.status === 'graded' && !!request,
    staleTime: Infinity,
    retry: false,
  }).data?.ai
  const card = useRef(null)
  // 좁은 화면에서는 결과가 지도 아래에 있어 보이지 않으므로 결과로 이동한다
  useEffect(() => {
    if (window.matchMedia('(max-width: 720px)').matches) card.current.scrollIntoView({ block: 'start' })
  }, [data])
  return (
    <div className="card" aria-live="polite" ref={card}>
      <p className="muted">{data.industry}{data.location && ` · ${data.location.gu ?? ''} (${data.location.accuracy})`}</p>
      <Grade data={data} />
      {data.guide && data.status === 'graded' && (
        <p className="summary">
          {ai ? ai.summary : data.guide.summary}
          {ai && <span className="ai-tag">AI 요약</span>}
        </p>
      )}
      {data.sample_count != null && (
        <p>
          근거 표본: 반경 1km에서 2015~2023년에 문을 연 같은 업종 <b>{data.sample_count}곳</b>
          <br />
          <small className="muted">
            지금은 닫은 곳도 포함해요. 문 연 지 3년이 지나야 결과를 알 수 있어서 2023년에 연 가게까지만 세요.
          </small>
        </p>
      )}
      {data.industry_trend && (
        <p>
          업종 자체의 폐업 경향: <b>{data.industry_trend}</b>
          {/* 등급이 없으면 '높음'이 이 위치의 평가로 읽힐 수 있어 근거를 밝힌다. 등급 결과는 요약 문장에 있다 */}
          {data.status !== 'graded' && data.industry_record && (
            <>
              <br />
              <small className="muted">
                이 위치가 아니라 서울 전체 기록이에요. 2015~2023년에 문을 연 {data.industry}{' '}
                {data.industry_record.count.toLocaleString()}곳 중 {data.industry_record.closed.toLocaleString()}곳이 3년 안에
                폐업해서 "{data.industry_trend}"이에요.
              </small>
            </>
          )}
        </p>
      )}
      {data.notes.map((n) => <p className="note" key={n}>{n}</p>)}
      {data.reasons.length > 0 && <Reasons reasons={data.reasons} lines={data.guide?.reasons} />}
      {data.nearby && (
        <section>
          <h3>반경 {data.nearby.radius_m}m의 같은 업종</h3>
          <dl className="tiles">
            <div><dt>영업 중</dt><dd>{data.nearby.open}</dd></div>
            <div><dt>최근 1년 개업</dt><dd>{data.nearby.opened_1y}</dd></div>
            <div><dt>최근 1년 폐업</dt><dd>{data.nearby.closed_1y}</dd></div>
          </dl>
        </section>
      )}
      {data.trade_area && <TradeArea area={data.trade_area} tableOnly={data.status === 'graded'} />}
      {ai ? <AiAdvice items={ai.advice} />
        : data.guide?.checkpoints.length > 0 && <Checkpoints items={data.guide.checkpoints} />}
      <p className="disclaimer">{data.disclaimer}</p>
      <p className="muted">데이터 기준일 {data.data_as_of} · 출처: 서울 열린데이터광장 인허가·상권분석 정보</p>
    </div>
  )
}
